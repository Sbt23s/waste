"""Phase 7: object tracking + line-crossing counting (conveyor belt) and approximate segmentation.
Tracker is a small pure-python IoU/centroid tracker (no extra dependency)."""
import os, json, time, uuid, base64, threading
from datetime import datetime
import cv2, numpy as np
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query
from fastapi.responses import Response
import auth
from config import DATA_DIR, ON_VERCEL
from db import Session, TrackRun, Camera
from detector import draw
from state import detector
import settings_api, models_api

router = APIRouter(prefix="/api", tags=["tracking"])
MIN_TRACK_CONF = 0.5  # weak boxes flicker and would be counted as extra items
runs = {}  # id -> live state (frame jpeg, stop flag)
_lock = threading.Lock()


def iou(a, b):
    ix1, iy1, ix2, iy2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


class Tracker:
    def __init__(self, max_age=8):
        self.tracks, self.next_id, self.max_age = {}, 1, max_age

    def update(self, dets):
        """dets: list of dicts with 'box','material'. Adds d['track_id']; returns the list."""
        pairs = []
        for tid, t in self.tracks.items():
            for i, d in enumerate(dets):
                s = iou(t["box"], d["box"])
                if s < 0.15:  # fall back to centre distance (fast movers on a belt)
                    cx, cy = (d["box"][0] + d["box"][2]) / 2, (d["box"][1] + d["box"][3]) / 2
                    diag = max(1.0, ((t["box"][2] - t["box"][0]) ** 2 + (t["box"][3] - t["box"][1]) ** 2) ** 0.5)
                    dist = ((cx - t["c"][0]) ** 2 + (cy - t["c"][1]) ** 2) ** 0.5
                    s = 0.15 * max(0.0, 1 - dist / (1.2 * diag)) if dist < 1.2 * diag else 0.0
                if s > 0:
                    pairs.append((s, tid, i))
        used_t, used_d = set(), set()
        for s, tid, i in sorted(pairs, reverse=True):
            if tid in used_t or i in used_d:
                continue
            used_t.add(tid); used_d.add(i)
            t, d = self.tracks[tid], dets[i]
            t["prev"] = t["c"]
            t["box"], t["c"], t["age"] = d["box"], ((d["box"][0] + d["box"][2]) / 2, (d["box"][1] + d["box"][3]) / 2), 0
            t["hits"] += 1; self._vote(t, d)
            d["track_id"] = tid
        new_ids = set()
        for i, d in enumerate(dets):
            if i in used_d:
                continue
            c = ((d["box"][0] + d["box"][2]) / 2, (d["box"][1] + d["box"][3]) / 2)
            self.tracks[self.next_id] = {"box": d["box"], "c": c, "prev": c, "age": 0, "material": d["material"], "counted": False, "det": d, "hits": 1, "votes": {d["material"]: (d["confidence"], d)}}
            d["track_id"] = self.next_id; new_ids.add(self.next_id); self.next_id += 1
        for tid in list(self.tracks):
            if tid not in used_t and tid not in new_ids:
                self.tracks[tid]["age"] += 1
                if self.tracks[tid]["age"] > self.max_age:
                    del self.tracks[tid]
        return dets

    @staticmethod
    def _vote(t, d):
        """Keep the label that has the most total confidence over the track's life (a flickering label must not split one item in two)."""
        c, best = t["votes"].get(d["material"], (0.0, d))
        t["votes"][d["material"]] = (c + d["confidence"], d if d["confidence"] >= best["confidence"] else best)
        m = max(t["votes"], key=lambda k: t["votes"][k][0])
        t["material"], t["det"] = m, t["votes"][m][1]

    def crossed(self, line, axis):
        """Newly counted tracks whose centre crossed the line since last frame. axis 'y' = horizontal line."""
        k = 1 if axis == "y" else 0
        out = []
        for tid, t in self.tracks.items():
            if t["counted"] or t["age"] > 0 or t["hits"] < 2:  # seen in >=2 frames: ignores one-frame false boxes
                continue
            if (t["prev"][k] - line) * (t["c"][k] - line) < 0:
                t["counted"] = True
                out.append(tid)
        return out


def _save(rid, **kw):
    with Session() as db:
        r = db.get(TrackRun, rid)
        for k, v in kw.items():
            setattr(r, k, v)
        db.commit()


def process_iter(rid, frames, line_pos, axis, user, location, step=2, total=None):
    """frames: iterator of BGR images. Counts every object once when it crosses the line."""
    st = runs[rid]
    tr = Tracker()
    counts = {"groups": {}, "materials": {}}
    n_total = 0
    from app_hooks import record_rows
    try:
        for i, frame in enumerate(frames, 1):
            if st["stop"]:
                break
            if i % step:
                continue
            h, w = frame.shape[:2]
            line = (h if axis == "y" else w) * line_pos
            t0 = time.time()
            dets = tr.update([d for d in detector.detect(frame, deep=False) if d["confidence"] >= MIN_TRACK_CONF])
            models_api.log_inference("tracking", len(dets), (time.time() - t0) * 1000, user)
            crossed = tr.crossed(line, axis)
            if crossed:
                rows = []
                for tid in crossed:
                    d = tr.tracks[tid]["det"]
                    counts["groups"][d["group"]] = counts["groups"].get(d["group"], 0) + 1
                    counts["materials"][d["material"]] = counts["materials"].get(d["material"], 0) + 1
                    n_total += 1; rows.append(d)
                    st.setdefault("items", []).append({"n": n_total, "track": tid, "label": d["label"], "material": d["material"], "group": d["group"],
                                                      "confidence": round(d["confidence"], 2), "at": datetime.now().strftime("%H:%M:%S")})
                record_rows("tracking", rows, user, location, rid)
            img = draw(frame.copy(), dets)
            p1, p2 = ((0, int(line)), (w, int(line))) if axis == "y" else ((int(line), 0), (int(line), h))
            cv2.line(img, p1, p2, (0, 0, 255), 2)
            for d in dets:
                cv2.putText(img, f"#{d['track_id']}", (d["box"][0], d["box"][3] + 14), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 1)
            st["jpeg"] = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 70])[1].tobytes()
            st["counts"], st["total"] = counts, n_total
            if total:
                st["progress"] = round(100 * i / total, 1)
            if i % 20 == 0:
                _save(rid, counts=json.dumps(counts), total=n_total, progress=st.get("progress", 0))
            yield
        status = "stopped" if st["stop"] else "done"
    except Exception as e:
        status = "failed"; st["error"] = str(e)[:200]
    st["status"] = status
    _save(rid, status=status, counts=json.dumps(counts), total=n_total, progress=100 if status == "done" else st.get("progress", 0))


def process(*a, **k):
    for _ in process_iter(*a, **k):
        pass


def start(rid, frames, *a):
    """Local/server: a background thread. Serverless (threads are frozen between requests): the status polls drive the work."""
    if ON_VERCEL:
        runs[rid]["gen"] = process_iter(rid, frames, *a)
    else:
        threading.Thread(target=process, args=(rid, frames, *a), daemon=True).start()


def _pump(rid, budget=7.0):
    st = runs.get(rid)
    if not st or "gen" not in st or st["status"] != "running":
        return
    with _lock:
        t0 = time.time()
        try:
            while time.time() - t0 < budget:
                next(st["gen"])
        except StopIteration:
            st.pop("gen", None)


def _new_run(name, line_pos, user):
    with _lock:
        if any(s["status"] == "running" for s in runs.values()):
            raise HTTPException(409, "Another tracking run is active - stop it first (keeps CPU/RAM low)")
        rid = uuid.uuid4().hex[:10]
        runs[rid] = {"status": "running", "stop": False, "counts": {"groups": {}, "materials": {}}, "total": 0, "progress": 0, "jpeg": None}
    with Session() as db:
        db.add(TrackRun(id=rid, name=name[:120], line_pos=line_pos, user_id=user["id"])); db.commit()
    return rid


def _video_frames(path):
    cap = cv2.VideoCapture(path)
    try:
        while True:
            ok, f = cap.read()
            if not ok:
                break
            yield f
    finally:
        cap.release()
        try:
            os.remove(path)
        except OSError:
            pass


@router.post("/tracking/video")
async def track_video(file: UploadFile = File(...), line: float = Form(0.5), axis: str = Form("y"), location: str = Form(None),
                      u=Depends(auth.need("tracking.use"))):
    if axis not in ("x", "y") or not 0.05 <= line <= 0.95:
        raise HTTPException(400, "axis x|y and line 0.05-0.95")
    rid = _new_run(file.filename or "video", line, u)
    path = os.path.join(DATA_DIR, f"track_{rid}_{os.path.basename(file.filename or 'v.mp4')}")
    with open(path, "wb") as f:
        while ch := await file.read(1 << 20):
            f.write(ch)
    cap = cv2.VideoCapture(path); n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or None; cap.release()
    start(rid, _video_frames(path), line, axis, u, location or settings_api.get_setting("default_location"), 2, n)
    return {"id": rid}


@router.post("/tracking/camera")
def track_camera(camera_id: int, line: float = 0.5, axis: str = "y", u=Depends(auth.need("tracking.use"))):
    with Session() as db:
        c = db.get(Camera, camera_id)
    if not c:
        raise HTTPException(404, "Camera not found")
    rid = _new_run("camera: " + c.name, line, u)
    src = int(c.url) if c.url.isdigit() else c.url

    def frames(stop=runs[rid]):
        cap = cv2.VideoCapture(src)
        try:
            while not stop["stop"]:
                ok, f = cap.read()
                if not ok:
                    time.sleep(0.3); continue
                yield f
        finally:
            cap.release()
    start(rid, frames(), line, axis, u, settings_api.get_setting("default_location"), 3)
    return {"id": rid}


def _state(rid):
    _pump(rid)
    st = runs.get(rid)
    if st:
        return {"id": rid, "status": st["status"], "progress": st["progress"], "counts": st["counts"], "total": st["total"], "error": st.get("error"), "items": st.get("items", [])[-100:]}
    with Session() as db:
        r = db.get(TrackRun, rid)
    if not r:
        raise HTTPException(404)
    return {"id": rid, "status": r.status, "progress": r.progress, "counts": json.loads(r.counts) if r.counts else {"groups": {}, "materials": {}}, "total": r.total}


@router.get("/tracking/runs")
def list_runs(u=Depends(auth.need("tracking.use"))):
    with Session() as db:
        return [{"id": r.id, "name": r.name, "status": r.status, "total": r.total, "created": r.created.strftime("%Y-%m-%d %H:%M"),
                 "counts": json.loads(r.counts) if r.counts else {}} for r in db.query(TrackRun).order_by(TrackRun.created.desc()).limit(30)]


@router.get("/tracking/{rid}")
def run_state(rid: str, u=Depends(auth.need("tracking.use"))):
    return _state(rid)


@router.get("/tracking/{rid}/frame")
def run_frame(rid: str, u=Depends(auth.need("tracking.use"))):
    st = runs.get(rid)
    if not st or not st.get("jpeg"):
        raise HTTPException(404)
    return Response(st["jpeg"], media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.post("/tracking/{rid}/stop")
def run_stop(rid: str, u=Depends(auth.need("tracking.use"))):
    if rid in runs:
        runs[rid]["stop"] = True
    return _state(rid)


# ---------------- segmentation (approximate, GrabCut inside each detected box) ----------------
@router.post("/detect/segment")
async def segment(file: UploadFile = File(...), u=Depends(auth.need("detect.use"))):
    """No segmentation model is bundled: masks are computed with OpenCV GrabCut inside each YOLO box (approximate outline)."""
    img = cv2.imdecode(np.frombuffer(await file.read(), np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(400, "Cannot decode image")
    dets = detector.detect(img)
    out = img.copy()
    res = []
    for d in dets:
        x1, y1, x2, y2 = d["box"]
        crop = img[y1:y2, x1:x2]
        if crop.shape[0] < 10 or crop.shape[1] < 10:
            continue
        sc = min(1.0, 160 / max(crop.shape[:2]))
        small = cv2.resize(crop, None, fx=sc, fy=sc)
        mask = np.zeros(small.shape[:2], np.uint8)
        try:
            cv2.grabCut(small, mask, (2, 2, small.shape[1] - 4, small.shape[0] - 4), np.zeros((1, 65)), np.zeros((1, 65)), 3, cv2.GC_INIT_WITH_RECT)
        except cv2.error:
            continue
        fg = cv2.resize(((mask == 1) | (mask == 3)).astype(np.uint8), (crop.shape[1], crop.shape[0]), interpolation=cv2.INTER_NEAREST)
        cs, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not cs:
            continue
        c = max(cs, key=cv2.contourArea) + np.array([x1, y1])
        cv2.polylines(out, [c], True, (0, 255, 255), 2)
        ov = out.copy(); cv2.fillPoly(ov, [c], (0, 200, 255)); out = cv2.addWeighted(ov, 0.25, out, 0.75, 0)
        res.append({"label": d["label"], "material": d["material"], "mask_area_px": int(cv2.contourArea(c)),
                    "mask_pct_of_box": round(100 * cv2.contourArea(c) / max(1, (x2 - x1) * (y2 - y1)), 1)})
    ok, buf = cv2.imencode(".jpg", draw(out, dets), [cv2.IMWRITE_JPEG_QUALITY, 80])
    return {"objects": res, "method": "grabcut (approximate)", "annotated": "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()}
