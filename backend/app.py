import os, json, time, uuid, threading
import cv2, numpy as np
from fastapi import FastAPI, UploadFile, File, HTTPException, Request, Query
from fastapi.responses import StreamingResponse, FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from detector import draw, summarize, ROOT
from config import DATA_DIR
from state import detector
from app_hooks import record_rows
from db import Session, Detection, Camera
from sqlalchemy import func
from fastapi import Depends
import auth
from db import User, Role
from datetime import datetime

DATA = DATA_DIR
os.makedirs(DATA, exist_ok=True)

app = FastAPI(title="Smart Waste AI")


from detector import MLUnavailable
from fastapi.responses import JSONResponse


@app.exception_handler(MLUnavailable)
async def _ml_unavailable(request, exc):
    return JSONResponse({"detail": "Detection is not available on this online demo (the AI engine needs a bigger server). "
                                   "Run the app on your own computer or a VM for image / video / camera detection."}, status_code=503)


auth.seed()
import settings_api, models_api, dataset_api, training_api, tracking_api, history_api, ops_api, iot_api, admin_api, branding_api, account_api, scans_api
settings_api.seed_categories()
settings_api.apply_runtime()
for _m in (settings_api, models_api, dataset_api, training_api, tracking_api, history_api, ops_api, iot_api, admin_api, branding_api, account_api, scans_api):
    app.include_router(_m.router)
videos = {}  # id -> {path, summary}


def load(p, default):
    try:
        return json.load(open(p))
    except Exception:
        return default


def record(source, dets, user=None, location=None, run_id=None):
    if dets:
        record_rows(source, dets, user, location, run_id)


_live_seen = {}  # (user, label) -> last time a live-camera detection was stored


def _live_new(dets, user, hold=6.0):
    """A camera sees the same item many times a second; store one row per (user, label) every `hold` seconds."""
    now, out = time.time(), []
    for d in dets:
        k = (user and user["id"], d["label"])
        if now - _live_seen.get(k, 0) >= hold:
            _live_seen[k] = now; out.append(d)
    return out


MAX_SIDE = 1600  # bigger photos are scaled down first: same accuracy for 224px classifier, far less RAM / time


def run_detect(img, source, user, location=None, mode="image"):
    """detect + record + inference log (shared by image / webcam endpoints)."""
    t = time.time()
    dets = detector.detect(img, mode=mode)
    ms = (time.time() - t) * 1000
    models_api.log_inference(source, len(dets), ms, user)
    new = _live_new(dets, user) if source == "webcam" else dets
    record(source, new, user, location or settings_api.get_setting("default_location"))
    run_detect.new = new  # webcam: only the items first seen in the last few seconds
    return dets, round(ms)


def thumb(img, box, side=160):
    x1, y1, x2, y2 = box
    pad = int(0.06 * max(x2 - x1, y2 - y1))
    h, w = img.shape[:2]
    c = img[max(0, y1 - pad):min(h, y2 + pad), max(0, x1 - pad):min(w, x2 + pad)]
    if c.size == 0:
        return None
    s = side / max(c.shape[:2])
    c = cv2.resize(c, (max(1, int(c.shape[1] * s)), max(1, int(c.shape[0] * s))), interpolation=cv2.INTER_AREA)
    import base64
    return "data:image/jpeg;base64," + base64.b64encode(jpeg(c, 80)).decode()


def decode(data: bytes):
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(400, "Cannot decode image")
    return img


def jpeg(img, q=80):
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])[1].tobytes()


def mjpeg(frames):
    for f in frames:
        yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg(f) + b"\r\n"


@app.get("/api/info")
def info(u=Depends(auth.current_user)):
    return detector.info()


@app.post("/api/detect/image")
async def detect_image(file: UploadFile = File(...), location: str = Query(None), u=Depends(auth.need("detect.use"))):
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "The file is empty")
    if len(raw) > 25 * 1024 * 1024:
        raise HTTPException(413, "Image is larger than 25 MB")
    img = decode(raw)
    if max(img.shape[:2]) > MAX_SIDE:
        s = MAX_SIDE / max(img.shape[:2])
        img = cv2.resize(img, (int(img.shape[1] * s), int(img.shape[0] * s)), interpolation=cv2.INTER_AREA)
    dets, ms = run_detect(img, "image", u, location)
    import base64
    out = [{**d, "id": i, "thumb": thumb(img, d["box"])} for i, d in enumerate(dets, 1)]
    ann = jpeg(draw(img.copy(), dets), 85)
    summ = summarize(dets)
    sid = scans_api.save_scan(u, file.filename, ann, out, summ, ms)
    return {"detections": out, "summary": summ, "width": img.shape[1], "height": img.shape[0], "ms": ms, "scan_id": sid,
            "annotated": "data:image/jpeg;base64," + base64.b64encode(ann).decode()}


@app.post("/api/detect/frame")  # live browser webcam: send JPEG, get boxes (drawn client-side)
async def detect_frame(file: UploadFile = File(...), location: str = Query(None), u=Depends(auth.need("detect.use"))):
    img = decode(await file.read())
    dets, ms = run_detect(img, "webcam", u, location, mode="live")
    fresh = [d for d in dets if any(d is n for n in getattr(run_detect, "new", []))]
    if fresh:  # a new item appeared: keep the frame + close-ups in the Live Camera table
        if max(img.shape[:2]) > MAX_SIDE:
            pass
        out = [{**d, "id": i, "thumb": thumb(img, d["box"])} for i, d in enumerate(fresh, 1)]
        scans_api.save_scan(u, "Live camera", jpeg(draw(img.copy(), fresh), 85), out, summarize(fresh), ms, source="live")
    return {"detections": dets, "ms": ms, "summary": summarize(dets), "width": img.shape[1], "height": img.shape[0]}


# ---------- video upload (annotated stream) ----------
@app.post("/api/video")
async def upload_video(file: UploadFile = File(...), u=Depends(auth.need("detect.use"))):
    vid = uuid.uuid4().hex[:8]
    path = os.path.join(DATA, f"{vid}_{os.path.basename(file.filename or 'v.mp4')}")
    with open(path, "wb") as f:
        while chunk := await file.read(1 << 20):
            f.write(chunk)
    videos[vid] = {"path": path, "summary": {"total": 0, "groups": {}, "materials": {}}, "done": False, "progress": 0}
    return {"id": vid}


def video_frames(vid):
    v = videos[vid]
    cap = cv2.VideoCapture(v["path"])
    n = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    i, seen = 0, v["summary"]
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        i += 1
        if i % 2:  # every 2nd frame for speed
            dets = detector.detect(frame, mode="live")
            record("video", dets)
            s = summarize(dets)
            seen["total"] = max(seen["total"], s["total"])
            for k in ("groups", "materials"):
                for key, c in s[k].items():
                    seen[k][key] = max(seen[k].get(key, 0), c)  # peak simultaneous count
            v["last"] = s
            yield draw(frame, dets)
        v["progress"] = round(100 * i / n)
    v["done"] = True
    cap.release()


@app.get("/api/video/{vid}/stream")
def video_stream(vid: str, u=Depends(auth.need("detect.use"))):
    if vid not in videos:
        raise HTTPException(404)
    return StreamingResponse(mjpeg(video_frames(vid)), media_type="multipart/x-mixed-replace; boundary=frame")


@app.get("/api/video/{vid}/status")
def video_status(vid: str, u=Depends(auth.need("detect.use"))):
    if vid not in videos:
        raise HTTPException(404)
    return videos[vid]


# ---------- IP / RTSP / USB cameras ----------
class Cam(BaseModel):
    name: str
    url: str  # rtsp://..., http://.../video, or 0/1 for local USB cam


def cams():
    with Session() as db:
        return [{"id": str(c.id), "name": c.name, "url": c.url} for c in db.query(Camera).all()]


@app.get("/api/cameras")
def list_cams(u=Depends(auth.need("camera.view"))):
    return cams()


@app.post("/api/cameras")
def add_cam(c: Cam, u=Depends(auth.need("camera.manage"))):
    with Session() as db:
        db.add(Camera(name=c.name, url=c.url))
        db.commit()
    return cams()


@app.delete("/api/cameras/{cid}")
def del_cam(cid: int, u=Depends(auth.need("camera.manage"))):
    with Session() as db:
        db.query(Camera).filter(Camera.id == cid).delete()
        db.commit()
    return cams()


def cam_frames(url):
    src = int(url) if url.isdigit() else url
    cap = cv2.VideoCapture(src)
    last = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                time.sleep(0.5)
                cap.release()
                cap = cv2.VideoCapture(src)
                if not cap.isOpened():
                    break
                continue
            if time.time() - last < 0.12:  # ~8 fps inference cap
                continue
            last = time.time()
            dets = detector.detect(frame, mode="live")
            record("camera", dets)
            yield draw(frame, dets)
    finally:
        cap.release()


@app.get("/api/stream/{cid}")
def stream(cid: str, u=Depends(auth.need("camera.view"))):
    c = next((c for c in cams() if c["id"] == cid), None)
    if not c:
        raise HTTPException(404)
    return StreamingResponse(mjpeg(cam_frames(c["url"])), media_type="multipart/x-mixed-replace; boundary=frame")


@app.get("/api/stats")
def get_stats(u=Depends(auth.need("dashboard.view"))):
    with Session() as db:
        groups = dict(db.query(Detection.grp, func.count()).group_by(Detection.grp).all())
        mats = dict(db.query(Detection.material, func.count()).group_by(Detection.material).all())
        ev = db.query(Detection).order_by(Detection.id.desc()).limit(25).all()
        return {"total": sum(groups.values()), "groups": groups, "materials": mats,
                "events": [{"t": e.created.strftime("%H:%M:%S"), "source": e.source,
                            "label": e.label, "group": e.grp, "confidence": e.confidence} for e in ev]}


@app.post("/api/stats/reset")
def reset(u=Depends(auth.need("stats.reset"))):
    auth.audit("stats.reset", u)
    with Session() as db:
        db.query(Detection).delete()
        db.commit()
    return get_stats(u)


class Reg(BaseModel):
    name: str
    email: str
    password: str


class Login(BaseModel):
    email: str
    password: str


@app.post("/api/auth/register")
def register(r: Reg, request: Request):
    if not settings_api.get_setting("allow_registration", True):
        raise HTTPException(403, "Self-registration is turned off. Ask an administrator to create your account.")
    email = account_api.check_email(r.email); account_api.check_password(r.password)
    if not r.name.strip() or len(r.name.strip()) > 80:
        raise HTTPException(400, "Please enter your name")
    with Session() as db:
        if db.query(User).filter(User.email == email).first():
            raise HTTPException(400, "Email already registered")
        role = db.query(Role).filter(Role.name == "user").first()
        u = User(name=r.name.strip(), email=email, password=auth.hash_pw(r.password), role_id=role.id)
        db.add(u); db.commit()
        auth.audit("auth.register", {"id": u.id, "email": u.email}, ip=request.client and request.client.host)
        return {"token": auth.token_for(u), "user": auth.user_dict(db, u)}


@app.post("/api/auth/login")
def login(r: Login, request: Request):
    ip = request.client and request.client.host
    keys = (r.email.strip().lower(), "ip:" + str(ip))
    account_api.throttle_check(*keys)
    with Session() as db:
        u = db.query(User).filter(User.email == r.email.strip().lower()).first()
        if not u or not auth.check_pw(r.password, u.password):
            account_api.throttle_fail(*keys)
            auth.audit("auth.login_failed", {"email": r.email.lower()}, ip=ip)
            raise HTTPException(401, "Invalid email or password")
        if not u.active:
            raise HTTPException(403, "Account disabled")
        account_api.throttle_clear(*keys)
        u.last_login = datetime.now(); db.commit()
        auth.audit("auth.login", {"id": u.id, "email": u.email}, ip=ip)
        return {"token": auth.token_for(u), "user": auth.user_dict(db, u)}


@app.get("/api/auth/me")
def me(u=Depends(auth.current_user)):
    return u


@app.get("/api/users")
def users(u=Depends(auth.need("users.manage"))):
    with Session() as db:
        roles = [{"name": r.name, "label": r.label} for r in db.query(Role).all()]
        us = [{**auth.user_dict(db, x), "last_login": x.last_login and x.last_login.strftime("%Y-%m-%d %H:%M")}
              for x in db.query(User).order_by(User.id).all()]
    return {"users": us, "roles": roles}


class UserEdit(BaseModel):
    role: str | None = None
    active: bool | None = None


@app.patch("/api/users/{uid}")
def edit_user(uid: int, e: UserEdit, me_=Depends(auth.need("users.manage"))):
    with Session() as db:
        x = db.get(User, uid)
        if not x:
            raise HTTPException(404)
        if x.id == me_["id"] and (e.active is False or (e.role and e.role != me_["role"])):
            raise HTTPException(400, "You cannot change your own role/status")
        if e.role:
            r = db.query(Role).filter(Role.name == e.role).first()
            if not r:
                raise HTTPException(400, "Unknown role")
            if r.name == "super_admin" and me_["role"] != "super_admin":
                raise HTTPException(403, "Only super admin can grant super admin")
            x.role_id = r.id
        if e.active is not None:
            x.active = e.active
        db.commit()
        auth.audit("user.update", me_, x.email, e.model_dump_json(exclude_none=True))
    return users(me_)


FRONT = os.path.join(ROOT, "frontend", "dist")
if not os.getenv("VERCEL"):  # on Vercel the static site is served by the platform, not by this function
    if not os.path.isdir(FRONT):
        os.makedirs(FRONT, exist_ok=True)
    app.mount("/", StaticFiles(directory=FRONT, html=True), name="front")
