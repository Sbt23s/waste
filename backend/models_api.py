"""Phase 5: model versions (register / activate / rollback), metrics and inference logs."""
import os, json, shutil, hashlib, tempfile
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
import auth
from config import MODELS_DIR
from db import Session, ModelVersion, InferenceLog
from state import detector

router = APIRouter(prefix="/api/models", tags=["models"])
VERSIONS = "versions"
LIVE = {"cls": "waste_cls.pt", "det": "waste_det.pt"}


def _sha(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def _abs(rel):
    p = os.path.normpath(os.path.join(MODELS_DIR, rel))
    if not p.startswith(os.path.normpath(MODELS_DIR)):
        raise HTTPException(400, "Bad path")
    return p


def vdict(v):
    p = os.path.join(MODELS_DIR, v.path)
    return {"id": v.id, "name": v.name, "kind": v.kind, "path": v.path, "job_id": v.job_id, "notes": v.notes,
            "metrics": json.loads(v.metrics) if v.metrics else None, "active": bool(v.active),
            "created": v.created.strftime("%Y-%m-%d %H:%M"), "activated": v.activated and v.activated.strftime("%Y-%m-%d %H:%M"),
            "exists": os.path.exists(p), "size_mb": round(os.path.getsize(p) / 1e6, 2) if os.path.exists(p) else None}


def register_version(name, kind, rel_path, job_id=None, metrics=None, notes=None):
    p = _abs(rel_path)
    with Session() as db:
        v = ModelVersion(name=name, kind=kind, path=rel_path, job_id=job_id, metrics=json.dumps(metrics) if metrics else None,
                         notes=notes, sha=_sha(p) if os.path.exists(p) else None)
        db.add(v); db.commit()
        return v.id


def scan():
    """Register model files found in models/ (read-only: nothing is moved or copied here)."""
    added = []
    if not os.path.isdir(MODELS_DIR):
        return added
    with Session() as db:
        known = {v.path for v in db.query(ModelVersion)}
        shas = {v.sha for v in db.query(ModelVersion) if v.sha}
        for root, _, files in os.walk(MODELS_DIR):
            for f in files:
                if not f.endswith(".pt"):
                    continue
                rel = os.path.relpath(os.path.join(root, f), MODELS_DIR).replace("\\", "/")
                if rel in known:
                    continue
                kind = "det" if "det" in f.lower() else "cls"
                sha = _sha(os.path.join(root, f))
                live = rel in LIVE.values()
                if sha in shas:  # same content already registered (e.g. the live file is a copy of a version)
                    continue
                db.add(ModelVersion(name=("Current " if live else "") + f, kind=kind, path=rel, sha=sha, active=live,
                                    activated=datetime.now() if live else None, notes="found in models/"))
                added.append(rel)
        db.commit()
    return added


def _snapshot_live(db, kind):
    """Before overwriting the live file make sure its current content exists as a version (so rollback is possible)."""
    live = os.path.join(MODELS_DIR, LIVE[kind])
    if not os.path.exists(live):
        return
    sha = _sha(live)
    if db.query(ModelVersion).filter(ModelVersion.sha == sha, ModelVersion.kind == kind, ModelVersion.path != LIVE[kind]).first():
        return
    os.makedirs(os.path.join(MODELS_DIR, VERSIONS), exist_ok=True)
    rel = f"{VERSIONS}/previous_{datetime.now():%Y%m%d_%H%M%S}_{LIVE[kind]}"
    shutil.copy2(live, _abs(rel))
    cur = db.query(ModelVersion).filter(ModelVersion.path == LIVE[kind]).first()
    if cur:  # the 'Current waste_cls.pt' row now points at the snapshot
        cur.path, cur.name = rel, "Previous " + LIVE[kind]
    else:
        db.add(ModelVersion(name="Previous " + LIVE[kind], kind=kind, path=rel, sha=sha, notes="auto snapshot before activation"))
    db.flush()


def _activate(db, v, user):
    src = _abs(v.path)
    if not os.path.exists(src):
        raise HTTPException(400, "Model file is missing on disk")
    if v.path != LIVE[v.kind]:
        _snapshot_live(db, v.kind)
        os.makedirs(MODELS_DIR, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=MODELS_DIR, suffix=".tmp"); os.close(fd)
        shutil.copyfile(src, tmp)
        os.replace(tmp, os.path.join(MODELS_DIR, LIVE[v.kind]))  # atomic swap
    db.query(ModelVersion).filter(ModelVersion.kind == v.kind).update({"active": False})
    v.active, v.activated = True, datetime.now()
    db.commit()
    detector.reload()
    auth.audit("model.activate", user, v.id, f"{v.name} ({v.kind})")


@router.get("")
def list_models(u=Depends(auth.need("models.manage"))):
    scan()
    with Session() as db:
        vs = db.query(ModelVersion).order_by(ModelVersion.id.desc()).all()
        return {"versions": [vdict(v) for v in vs], "runtime": detector.info()}


@router.post("/scan")
def rescan(u=Depends(auth.need("models.manage"))):
    return {"added": scan()}


@router.post("/{vid}/activate")
def activate(vid: int, u=Depends(auth.need("models.manage"))):
    with Session() as db:
        v = db.get(ModelVersion, vid)
        if not v:
            raise HTTPException(404)
        _activate(db, v, u)
    return list_models(u)


@router.post("/rollback/{kind}")
def rollback(kind: str, u=Depends(auth.need("models.manage"))):
    if kind not in LIVE:
        raise HTTPException(400, "kind must be cls or det")
    with Session() as db:
        cur = db.query(ModelVersion).filter(ModelVersion.kind == kind, ModelVersion.active == True).first()  # noqa: E712
        q = db.query(ModelVersion).filter(ModelVersion.kind == kind, ModelVersion.activated != None)  # noqa: E711
        if cur:
            q = q.filter(ModelVersion.id != cur.id)
        prev = q.order_by(ModelVersion.activated.desc(), ModelVersion.id.desc()).first()
        if not prev:
            raise HTTPException(400, "No previous version to roll back to")
        _activate(db, prev, u)
    return list_models(u)


class Notes(BaseModel):
    notes: str = ""
    name: str | None = None


@router.patch("/{vid}")
def edit(vid: int, b: Notes, u=Depends(auth.need("models.manage"))):
    with Session() as db:
        v = db.get(ModelVersion, vid)
        if not v:
            raise HTTPException(404)
        v.notes = b.notes[:300]
        if b.name:
            v.name = b.name[:80]
        db.commit()
    return list_models(u)


@router.delete("/{vid}")
def delete(vid: int, u=Depends(auth.need("models.manage"))):
    with Session() as db:
        v = db.get(ModelVersion, vid)
        if not v:
            raise HTTPException(404)
        if v.active:
            raise HTTPException(400, "Cannot delete the active model")
        if v.path.startswith(VERSIONS + "/") and os.path.exists(_abs(v.path)):
            os.remove(_abs(v.path))
        db.delete(v); db.commit()
    auth.audit("model.delete", u, vid)
    return list_models(u)


# ---------------- inference logs ----------------
def active_model_name():
    try:
        with Session() as db:
            names = [v.name for v in db.query(ModelVersion).filter(ModelVersion.active == True)]  # noqa: E712
        return " + ".join(names) if names else "builtin"
    except Exception:
        return "builtin"


_name_cache = {"t": 0, "v": "builtin"}


def log_inference(source, n, latency_ms, user=None):
    import time
    try:
        if time.time() - _name_cache["t"] > 30:
            _name_cache.update(t=time.time(), v=active_model_name())
        with Session() as db:
            db.add(InferenceLog(model=_name_cache["v"][:80], source=source, n_det=n, latency_ms=round(latency_ms, 1), user_id=user and user["id"]))
            db.commit()
    except Exception as e:
        print("[inference-log]", e)


@router.get("/logs/summary")
def log_summary(days: int = 7, u=Depends(auth.need("models.manage"))):
    since = datetime.now() - timedelta(days=days)
    with Session() as db:
        rows = db.query(InferenceLog.model, func.count(), func.avg(InferenceLog.latency_ms), func.avg(InferenceLog.n_det)) \
            .filter(InferenceLog.created >= since).group_by(InferenceLog.model).all()
        recent = db.query(InferenceLog).order_by(InferenceLog.id.desc()).limit(30).all()
    return {"by_model": [{"model": m, "count": c, "avg_latency_ms": round(a or 0, 1), "avg_detections": round(d or 0, 2)} for m, c, a, d in rows],
            "recent": [{"t": r.created.strftime("%Y-%m-%d %H:%M:%S"), "model": r.model, "source": r.source, "n": r.n_det,
                        "latency_ms": r.latency_ms} for r in recent]}
