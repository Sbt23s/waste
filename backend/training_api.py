"""Phase 4: training from the UI. Wraps training/train.py as a background subprocess ("job") and reports progress
from runs/<name>/results.csv. Only ONE training job may run at a time."""
import os, sys, csv, json, subprocess, threading, time
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
import auth, jobs, models_api
from config import ROOT, DATA_DIR, MODELS_DIR, RUNS_DIR, TRAIN_SCRIPT
from db import Session, Job, Dataset
import dataset_api

router = APIRouter(prefix="/api/training", tags=["training"])
LOGS = os.path.join(DATA_DIR, "jobs")
KINDS = ("train_cls", "train_det")
IMAGES = {"confusion_matrix.png", "confusion_matrix_normalized.png", "results.png", "val_batch0_pred.jpg", "labels.jpg"}
_monitors = set()


def _alive(pid):
    try:
        import psutil
        p = psutil.Process(pid)
        return p.is_running() and p.status() != psutil.STATUS_ZOMBIE and "train" in " ".join(p.cmdline()).lower()
    except Exception:
        return False


def _run_dir(j):
    return os.path.join(RUNS_DIR, j["params"].get("run_name", f"job{j['id']}"))


def read_series(run_dir):
    f = os.path.join(run_dir, "results.csv")
    out = {"epoch": [], "train_loss": [], "val_loss": [], "accuracy": [], "metric_name": "accuracy"}
    if not os.path.exists(f):
        return out
    try:
        with open(f, newline="") as fh:
            rows = list(csv.DictReader(fh))
    except Exception:
        return out
    for r in rows:
        r = {k.strip(): v for k, v in r.items() if k}
        num = lambda k: float(r[k]) if r.get(k) not in (None, "") else None
        try:
            tl = num("train/loss")
            if tl is None:
                parts = [num(k) for k in r if k.startswith("train/") and k.endswith("loss")]
                tl = sum(p for p in parts if p is not None) if parts else None
            vl = num("val/loss")
            if vl is None:
                parts = [num(k) for k in r if k.startswith("val/") and k.endswith("loss")]
                vl = sum(p for p in parts if p is not None) if parts else None
            acc = num("metrics/accuracy_top1")
            if acc is None:
                acc = num("metrics/mAP50-95(B)")
                out["metric_name"] = "mAP50-95"
            out["epoch"].append(int(float(r.get("epoch", len(out["epoch"]) + 1))))
        except Exception:
            continue
        out["train_loss"].append(tl); out["val_loss"].append(vl); out["accuracy"].append(acc)
    return out


def _tail(jid, n=25):
    try:
        with open(os.path.join(LOGS, f"{jid}.log"), errors="replace") as f:
            return f.read().replace("\r", "\n").splitlines()[-n:]
    except Exception:
        return []


def _monitor(jid):
    if jid in _monitors:
        return
    _monitors.add(jid)

    def go():
        try:
            while True:
                j = jobs.get(jid)
                if not j or j["status"] not in ("running", "queued"):
                    return
                ser = read_series(_run_dir(j))
                total = j["params"].get("epochs", 1)
                done = len(ser["epoch"])
                msg = f"epoch {done}/{total}" if done else "preparing (loading data / model)…"
                if j["pid"] and _alive(j["pid"]):
                    jobs.update(jid, progress=min(99, 100 * done / max(1, total)), message=msg)
                    time.sleep(2)
                    continue
                _finish(j, ser)
                return
        finally:
            _monitors.discard(jid)
    threading.Thread(target=go, daemon=True).start()


def _finish(j, ser):
    jid, p = j["id"], j["params"]
    saved = os.path.join(MODELS_DIR, p["save_as"])
    if j["status"] == "cancelled":
        return
    if os.path.exists(saved):
        accs = [a for a in ser["accuracy"] if a is not None]
        metrics = {"epochs_done": len(ser["epoch"]), ser["metric_name"]: round(accs[-1], 4) if accs else None,
                   "best_" + ser["metric_name"]: round(max(accs), 4) if accs else None,
                   "final_train_loss": ser["train_loss"][-1] if ser["train_loss"] else None,
                   "final_val_loss": ser["val_loss"][-1] if ser["val_loss"] else None, "dataset_id": j["dataset_id"], "params": p}
        vid = models_api.register_version(f"{p['kind']}-job{jid}", p["kind"], p["save_as"], jid, metrics,
                                          f"trained from UI, dataset #{j['dataset_id']}")
        jobs.update(jid, status="done", progress=100, finished=datetime.now(), message="finished - model registered (not yet active)",
                    result={"model_version_id": vid, "metrics": metrics})
    else:
        tail = [l for l in _tail(jid) if l.strip()]
        jobs.update(jid, status="failed", finished=datetime.now(), message=("training process ended without a model: " + (tail[-1] if tail else ""))[:290])


def resume():
    """After a server restart: keep following training processes that are still running; settle the rest."""
    with Session() as db:
        ids = [j.id for j in db.query(Job).filter(Job.kind.in_(KINDS), Job.status.in_(["queued", "running"]))]
    for i in ids:
        _monitor(i)
    jobs.mark_stale()


class Start(BaseModel):
    kind: str = "cls"  # cls | det
    dataset_id: int | None = None
    data_yaml: str | None = None  # det only: path relative to data/ of a YOLO data.yaml
    epochs: int = 10
    imgsz: int = 224
    batch: int = 16


def running_job():
    with Session() as db:
        j = db.query(Job).filter(Job.kind.in_(KINDS), Job.status.in_(["queued", "running"])).first()
        return j and j.id


@router.post("/start")
def start(b: Start, u=Depends(auth.need("training.manage"))):
    if b.kind not in ("cls", "det"):
        raise HTTPException(400, "kind must be cls or det")
    if not 1 <= b.epochs <= 300 or not 1 <= b.batch <= 64 or not 32 <= b.imgsz <= 1280:
        raise HTTPException(400, "epochs 1-300, batch 1-64, imgsz 32-1280")
    if running_job():
        raise HTTPException(409, f"Training job #{running_job()} is already running")
    try:
        import psutil
        free = psutil.virtual_memory().available / 1e9
        if free < float(os.getenv("MIN_FREE_RAM_GB", "0.8")):
            raise HTTPException(503, f"Only {free:.1f} GB RAM free - close other programs (e.g. another training) first")
    except ImportError:
        pass
    args, ds_id = [], b.dataset_id
    if b.kind == "cls":
        with Session() as db:
            ds = dataset_api.get_ds(db, b.dataset_id or 0)
            sp = dataset_api.split_dir(ds)
        if not sp:
            raise HTTPException(400, "Dataset has no train/val split yet - run 'Split' first")
        args = ["--dataset", sp]
    else:
        y = os.path.normpath(os.path.join(DATA_DIR, b.data_yaml or ""))
        if not b.data_yaml or not y.startswith(os.path.normpath(DATA_DIR)) or not os.path.isfile(y):
            raise HTTPException(400, "data_yaml must be an existing file inside the data/ folder")
        args = ["--det-data", y]
    jid = jobs.create("train_" + b.kind, {}, ds_id, u)
    run_name = f"job{jid}"
    save_as = f"versions/{run_name}_{b.kind}.pt"
    params = {**b.model_dump(), "run_name": run_name, "save_as": save_as}
    cmd = [sys.executable, TRAIN_SCRIPT, "--epochs", str(b.epochs), "--imgsz", str(b.imgsz), "--batch", str(b.batch),
           "--name", run_name, "--save-as", save_as] + args
    os.makedirs(LOGS, exist_ok=True)
    env = {**os.environ, "RUNS_DIR": RUNS_DIR, "MODELS_DIR": MODELS_DIR, "PYTHONUNBUFFERED": "1"}
    try:
        log = open(os.path.join(LOGS, f"{jid}.log"), "wb")
        proc = subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env=env,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:
        jobs.update(jid, status="failed", message=str(e)[:290], finished=datetime.now())
        raise HTTPException(500, f"Could not start training: {e}")
    jobs.update(jid, status="running", started=datetime.now(), pid=proc.pid, params=json.dumps(params), message="starting")
    _monitor(jid)
    auth.audit("training.start", u, jid, json.dumps(params))
    return jobs.get(jid)


@router.get("/jobs")
def list_jobs(u=Depends(auth.need("training.manage"))):
    with Session() as db:
        return [jobs.as_dict(j) for j in db.query(Job).filter(Job.kind.in_(KINDS)).order_by(Job.id.desc()).limit(50)]


@router.get("/jobs/{jid}")
def job(jid: int, u=Depends(auth.need("training.manage"))):
    j = jobs.get(jid)
    if not j or j["kind"] not in KINDS:
        raise HTTPException(404)
    rd = _run_dir(j)
    j["series"] = read_series(rd)
    j["log"] = _tail(jid)
    j["images"] = [n for n in IMAGES if os.path.exists(os.path.join(rd, n))]
    return j


@router.get("/jobs/{jid}/image/{name}")
def job_image(jid: int, name: str, u=Depends(auth.need("training.manage"))):
    j = jobs.get(jid)
    if not j or name not in IMAGES:
        raise HTTPException(404)
    p = os.path.join(_run_dir(j), name)
    if not os.path.isfile(p):
        raise HTTPException(404)
    return FileResponse(p)


@router.post("/jobs/{jid}/cancel")
def cancel(jid: int, u=Depends(auth.need("training.manage"))):
    j = jobs.get(jid)
    if not j or j["kind"] not in KINDS:
        raise HTTPException(404)
    if j["status"] != "running":
        raise HTTPException(400, "Job is not running")
    if j["pid"] and _alive(j["pid"]):  # only ever our own recorded training process
        import psutil
        p = psutil.Process(j["pid"])
        for c in p.children(recursive=True):
            try: c.terminate()
            except Exception: pass
        p.terminate()
    jobs.update(jid, status="cancelled", finished=datetime.now(), message="cancelled by user")
    auth.audit("training.cancel", u, jid)
    return jobs.get(jid)


resume()
