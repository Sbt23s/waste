"""Image scan history: every uploaded image is stored with its annotated picture and results."""
import os, json
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
import auth
from config import DATA_DIR, ON_VERCEL
from sqlalchemy.orm import defer
from db import Session, ScanRecord

router = APIRouter(prefix="/api/scans", tags=["scans"])
SCAN_DIR = os.path.join(DATA_DIR, "scans")
os.makedirs(SCAN_DIR, exist_ok=True)


def img_path(sid):
    return os.path.join(SCAN_DIR, f"{int(sid)}.jpg")


def save_scan(u, filename, annotated_jpeg, dets, summary, ms, source="image"):
    """Store one scan; never raises (history must not break detection)."""
    try:
        from categories import BIO
        bio = sum(1 for d in dets if d["group"] == BIO)
        with Session() as db:
            r = ScanRecord(user_id=u["id"], user=u["name"], filename=(filename or "image")[:255], source=source, total=len(dets), bio=bio,
                           dry=len(dets) - bio, ms=int(ms or 0), result=json.dumps({"detections": dets, "summary": summary}),
                           image_data=annotated_jpeg if ON_VERCEL else None)
            db.add(r); db.commit(); sid = r.id
        with open(img_path(sid), "wb") as f:
            f.write(annotated_jpeg)
        return sid
    except Exception:
        return None


def _labels(r):
    try:
        return ", ".join(f"{d['label']} ({int(d['confidence'] * 100)}%)" for d in json.loads(r.result or "{}").get("detections", []))
    except Exception:
        return ""


def _row(r):
    return {"items": _labels(r), "id": r.id, "created": r.created.isoformat(timespec="seconds"), "user": r.user, "filename": r.filename, "source": r.source,
            "total": r.total, "bio": r.bio, "dry": r.dry, "ms": r.ms, "has_image": ON_VERCEL or os.path.isfile(img_path(r.id))}


def _can_see_all(u):
    return "users.manage" in u["permissions"]


@router.get("")
def list_scans(limit: int = 100, source: str = "image", u=Depends(auth.need("detect.use"))):
    with Session() as db:
        q = db.query(ScanRecord).options(defer(ScanRecord.image_data)).filter(ScanRecord.source == source)
        if not _can_see_all(u):
            q = q.filter(ScanRecord.user_id == u["id"])
        return [_row(r) for r in q.order_by(ScanRecord.id.desc()).limit(max(1, min(limit, 500)))]


def _get(db, sid, u):
    r = db.get(ScanRecord, sid)
    if not r or (not _can_see_all(u) and r.user_id != u["id"]):
        raise HTTPException(404, "Scan not found")
    return r


@router.get("/{sid}")
def one_scan(sid: int, u=Depends(auth.need("detect.use"))):
    with Session() as db:
        r = _get(db, sid, u)
        out = _row(r); out.update(json.loads(r.result or "{}"))
        out["annotated"] = f"/api/scans/{sid}/image"
        return out


@router.get("/{sid}/image")
def scan_image(sid: int, u=Depends(auth.current_user)):
    with Session() as db:
        r = _get(db, sid, u)
        if r.image_data:
            from fastapi.responses import Response
            return Response(bytes(r.image_data), media_type="image/jpeg")
    if not os.path.isfile(img_path(sid)):
        raise HTTPException(404, "Image file missing")
    return FileResponse(img_path(sid), media_type="image/jpeg")


@router.delete("/{sid}")
def del_scan(sid: int, u=Depends(auth.need("detect.use"))):
    with Session() as db:
        r = _get(db, sid, u); db.delete(r); db.commit()
    try:
        os.remove(img_path(sid))
    except OSError:
        pass
    return {"ok": True}
