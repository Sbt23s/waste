"""Phase 11: system health, audit logs, backups."""
import os, io, csv, json, time, shutil, zipfile, platform, sys
from datetime import datetime, date, timedelta
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response
from sqlalchemy import text, func
import auth
from config import DATA_DIR, MODELS_DIR, RUNS_DIR
from db import Session, Base, AuditLog, engine, Job
from state import detector

router = APIRouter(prefix="/api", tags=["admin"])
STARTED = time.time()
BACKUPS = os.path.join(DATA_DIR, "backups")


@router.get("/health")
def health():
    """Public, cheap liveness probe (used by Docker / Nginx / load balancers)."""
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
        return {"status": "ok", "db": engine.dialect.name}
    except Exception as e:
        raise HTTPException(503, f"database unavailable: {str(e)[:100]}")


@router.get("/admin/health")
def system_health(u=Depends(auth.need("system.admin"))):
    t = time.time()
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
        db = {"ok": True, "dialect": engine.dialect.name, "latency_ms": round((time.time() - t) * 1000, 1)}
    except Exception as e:
        db = {"ok": False, "error": str(e)[:150]}
    with Session() as db_:
        counts = {t_.name: db_.execute(text(f"SELECT COUNT(*) FROM {t_.name}")).scalar() for t_ in Base.metadata.sorted_tables}
        running = db_.query(Job).filter(Job.status == "running").count()
    du = shutil.disk_usage(DATA_DIR)
    out = {"status": "ok" if db["ok"] else "degraded", "uptime_s": int(time.time() - STARTED), "python": sys.version.split()[0],
           "platform": platform.platform(), "database": db, "table_rows": counts, "running_jobs": running, "detector": detector.info(),
           "disk": {"total_gb": round(du.total / 1e9, 1), "free_gb": round(du.free / 1e9, 1), "used_pct": round(100 * (du.total - du.free) / du.total, 1)},
           "folders_mb": {n: _size_mb(p) for n, p in (("data", DATA_DIR), ("models", MODELS_DIR), ("runs", RUNS_DIR))}}
    try:
        import psutil
        vm = psutil.virtual_memory()
        out["memory"] = {"total_gb": round(vm.total / 1e9, 1), "available_gb": round(vm.available / 1e9, 1), "used_pct": vm.percent}
        out["cpu_pct"] = psutil.cpu_percent(interval=0.2)
        out["process_mem_mb"] = round(psutil.Process().memory_info().rss / 1e6)
    except Exception:
        pass
    return out


def _size_mb(path, limit=20000):
    tot, n = 0, 0
    for r, _, fs in os.walk(path):
        for f in fs:
            n += 1
            if n > limit:
                return None  # too many files to scan quickly
            try:
                tot += os.path.getsize(os.path.join(r, f))
            except OSError:
                pass
    return round(tot / 1e6, 1)


# ---------------- audit ----------------
def _audit_q(db, action, user, date_from, date_to, q):
    x = db.query(AuditLog)
    if action: x = x.filter(AuditLog.action.like(action + "%"))
    if user: x = x.filter(AuditLog.user.like(f"%{user}%"))
    if date_from: x = x.filter(AuditLog.created >= datetime.strptime(date_from[:10], "%Y-%m-%d"))
    if date_to: x = x.filter(AuditLog.created < datetime.strptime(date_to[:10], "%Y-%m-%d") + timedelta(days=1))
    if q: x = x.filter((AuditLog.detail.like(f"%{q}%")) | (AuditLog.target.like(f"%{q}%")))
    return x


def _arow(a):
    return {"id": a.id, "t": a.created.strftime("%Y-%m-%d %H:%M:%S"), "user": a.user, "action": a.action, "target": a.target, "detail": a.detail, "ip": a.ip}


@router.get("/admin/audit")
def audit(page: int = 1, size: int = 50, action: str = None, user: str = None, date_from: str = None, date_to: str = None, q: str = None,
          u=Depends(auth.need("audit.view"))):
    try:
        with Session() as db:
            x = _audit_q(db, action, user, date_from, date_to, q)
            total = x.count()
            rows = x.order_by(AuditLog.id.desc()).offset((max(1, page) - 1) * min(size, 200)).limit(min(size, 200)).all()
            actions = [a for (a,) in db.query(AuditLog.action).distinct()]
            return {"total": total, "rows": [_arow(a) for a in rows], "actions": sorted(actions)}
    except ValueError:
        raise HTTPException(400, "Dates must be YYYY-MM-DD")


@router.get("/admin/audit/export")
def audit_export(action: str = None, user: str = None, date_from: str = None, date_to: str = None, q: str = None, u=Depends(auth.need("audit.view"))):
    with Session() as db:
        rows = [_arow(a) for a in _audit_q(db, action, user, date_from, date_to, q).order_by(AuditLog.id.desc()).limit(50000)]
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["id", "time", "user", "action", "target", "detail", "ip"])
    [w.writerow([r["id"], r["t"], r["user"], r["action"], r["target"], r["detail"], r["ip"]]) for r in rows]
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="audit_log.csv"'})


# ---------------- backup ----------------
def _ser(v):
    return v.isoformat() if isinstance(v, (datetime, date)) else v


def make_backup(include_models=False):
    os.makedirs(BACKUPS, exist_ok=True)
    name = f"backup_{datetime.now():%Y%m%d_%H%M%S}.zip"
    path = os.path.join(BACKUPS, name)
    with Session() as db, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        manifest = {"created": datetime.now().isoformat(), "dialect": engine.dialect.name, "tables": {}}
        for t in Base.metadata.sorted_tables:
            rows = [{k: _ser(v) for k, v in r._mapping.items()} for r in db.execute(t.select())]
            manifest["tables"][t.name] = len(rows)
            z.writestr(f"db/{t.name}.json", json.dumps(rows))
        z.writestr("manifest.json", json.dumps(manifest, indent=1))
        if include_models and os.path.isdir(MODELS_DIR):
            for r, _, fs in os.walk(MODELS_DIR):
                for f in fs:
                    p = os.path.join(r, f)
                    z.write(p, "models/" + os.path.relpath(p, MODELS_DIR).replace("\\", "/"))
    keep = sorted(f for f in os.listdir(BACKUPS) if f.endswith(".zip"))[:-10]  # retain the 10 newest
    for f in keep:
        os.remove(os.path.join(BACKUPS, f))
    return name


def _binfo(f):
    p = os.path.join(BACKUPS, f)
    return {"name": f, "size_mb": round(os.path.getsize(p) / 1e6, 2), "created": datetime.fromtimestamp(os.path.getmtime(p)).strftime("%Y-%m-%d %H:%M:%S")}


@router.get("/admin/backups")
def backups(u=Depends(auth.need("system.admin"))):
    os.makedirs(BACKUPS, exist_ok=True)
    return [_binfo(f) for f in sorted(os.listdir(BACKUPS), reverse=True) if f.endswith(".zip")]


@router.post("/admin/backup")
def backup(include_models: bool = False, u=Depends(auth.need("system.admin"))):
    n = make_backup(include_models)
    auth.audit("system.backup", u, n, f"include_models={include_models}")
    return {"created": _binfo(n), "backups": backups(u)}


@router.get("/admin/backups/{name}")
def download(name: str, u=Depends(auth.need("system.admin"))):
    if name not in [b["name"] for b in backups(u)]:
        raise HTTPException(404)
    auth.audit("system.backup_download", u, name)
    return FileResponse(os.path.join(BACKUPS, name), filename=name, media_type="application/zip")


@router.delete("/admin/backups/{name}")
def delete_backup(name: str, u=Depends(auth.need("system.admin"))):
    if name not in [b["name"] for b in backups(u)]:
        raise HTTPException(404)
    os.remove(os.path.join(BACKUPS, name))
    auth.audit("system.backup_delete", u, name)
    return backups(u)
