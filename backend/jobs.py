"""Tiny job helper (DB-backed status; work runs in a thread or a subprocess)."""
import json, threading
from datetime import datetime
from db import Session, Job


def create(kind, params=None, dataset_id=None, user=None):
    with Session() as db:
        j = Job(kind=kind, params=json.dumps(params or {}), dataset_id=dataset_id, user_id=user and user["id"])
        db.add(j); db.commit()
        return j.id


def update(jid, **kw):
    with Session() as db:
        j = db.get(Job, jid)
        if not j:
            return
        for k, v in kw.items():
            if k == "result":
                v = json.dumps(v)
            setattr(j, k, v)
        db.commit()


def get(jid):
    with Session() as db:
        j = db.get(Job, jid)
        return j and as_dict(j)


def as_dict(j):
    f = lambda d: d and d.strftime("%Y-%m-%d %H:%M:%S")
    return {"id": j.id, "kind": j.kind, "status": j.status, "progress": round(j.progress or 0, 1), "message": j.message,
            "params": json.loads(j.params) if j.params else {}, "result": json.loads(j.result) if j.result else None,
            "dataset_id": j.dataset_id, "pid": j.pid, "created": f(j.created), "started": f(j.started), "finished": f(j.finished)}


def run_thread(jid, fn, *a):
    """Run fn(jid, *a) in a daemon thread; marks done/failed automatically."""
    def go():
        update(jid, status="running", started=datetime.now())
        try:
            res = fn(jid, *a)
            update(jid, status="done", progress=100, finished=datetime.now(), result=res or {})
        except Exception as e:
            update(jid, status="failed", message=str(e)[:290], finished=datetime.now())
    threading.Thread(target=go, daemon=True).start()


def mark_stale():
    """Jobs left 'running' by a previous server process can never finish -> mark failed on startup."""
    with Session() as db:
        for j in db.query(Job).filter(Job.status.in_(["queued", "running"])):
            if j.kind == "kaggle" or not j.pid:
                j.status, j.message, j.finished = "failed", "server restarted", datetime.now()
        db.commit()
