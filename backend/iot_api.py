"""Phase 10: IoT / auto-segregation. ESP32 / Raspberry Pi devices authenticate with an `X-Device-Key` header.
Typical device loop: POST /api/iot/device/classify (camera frame) -> servo command in the response;
POST /api/iot/device/telemetry (fill level, weight); GET /api/iot/device/commands (poll); POST .../ack.
A global SAFETY STOP blocks every servo command until released."""
import json, secrets, time
from datetime import datetime, timedelta
import cv2, numpy as np
from fastapi import APIRouter, Depends, HTTPException, Header, UploadFile, File
from pydantic import BaseModel, Field
import auth, settings_api, models_api
from app_hooks import record_rows
from db import Session, Device, DeviceCommand, SensorReading, Bin
from state import detector
import ops_api

router = APIRouter(prefix="/api/iot", tags=["iot"])
MANAGE = "iot.manage"
ONLINE_S = 60
DEFAULT_MAP = {"Biodegradable": {"channel": 0, "angle": 30, "route": "bio"},
               "Non-Biodegradable (Dry)": {"channel": 0, "angle": 150, "route": "dry"},
               "unknown": {"channel": 0, "angle": 90, "route": "reject"}}
fmt = lambda d: d and d.strftime("%Y-%m-%d %H:%M:%S")


def safety_on():
    return bool(settings_api.get_setting("iot_safety_stop", False))


def servo_map():
    m = settings_api.get_setting("iot_servo_map", None)
    return m if isinstance(m, dict) and m else DEFAULT_MAP


def device_auth(x_device_key: str = Header(None)):
    if not x_device_key:
        raise HTTPException(401, "Missing X-Device-Key")
    with Session() as db:
        d = db.query(Device).filter(Device.api_key == x_device_key).first()
        if not d or not d.active:
            raise HTTPException(401, "Unknown or disabled device")
        d.last_seen = datetime.now(); db.commit()
        return {"id": d.id, "name": d.name, "bin_id": d.bin_id}


def queue(db, dev_id, command, payload=None, status="pending"):
    c = DeviceCommand(device_id=dev_id, command=command, payload=json.dumps(payload) if payload is not None else None, status=status)
    db.add(c); db.flush()
    return c


def cdict(c):
    return {"id": c.id, "device_id": c.device_id, "command": c.command, "payload": json.loads(c.payload) if c.payload else None,
            "status": c.status, "created": fmt(c.created), "acked": fmt(c.acked)}


# ---------------- admin side ----------------
class DevIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: str = "esp32"
    bin_id: int | None = None
    active: bool = True


def ddict(d):
    on = bool(d.last_seen and datetime.now() - d.last_seen < timedelta(seconds=ONLINE_S))
    return {"id": d.id, "name": d.name, "kind": d.kind, "bin_id": d.bin_id, "active": bool(d.active), "api_key": d.api_key,
            "last_seen": fmt(d.last_seen), "online": on}


@router.get("/devices")
def devices(u=Depends(auth.need(MANAGE))):
    with Session() as db:
        return [ddict(d) for d in db.query(Device).order_by(Device.id)]


@router.post("/devices")
def add_device(b: DevIn, u=Depends(auth.need(MANAGE))):
    with Session() as db:
        d = Device(name=b.name, kind=b.kind, bin_id=b.bin_id, active=b.active, api_key=secrets.token_hex(16))
        db.add(d); db.commit()
        auth.audit("iot.device_create", u, d.id, b.name)
    return devices(u)


@router.put("/devices/{did}")
def edit_device(did: int, b: DevIn, u=Depends(auth.need(MANAGE))):
    with Session() as db:
        d = db.get(Device, did)
        if not d:
            raise HTTPException(404)
        d.name, d.kind, d.bin_id, d.active = b.name, b.kind, b.bin_id, b.active; db.commit()
    return devices(u)


@router.post("/devices/{did}/rotate-key")
def rotate(did: int, u=Depends(auth.need(MANAGE))):
    with Session() as db:
        d = db.get(Device, did)
        if not d:
            raise HTTPException(404)
        d.api_key = secrets.token_hex(16); db.commit()
    auth.audit("iot.key_rotate", u, did)
    return devices(u)


@router.delete("/devices/{did}")
def del_device(did: int, u=Depends(auth.need(MANAGE))):
    with Session() as db:
        db.query(DeviceCommand).filter(DeviceCommand.device_id == did).delete()
        db.query(SensorReading).filter(SensorReading.device_id == did).delete()
        db.query(Device).filter(Device.id == did).delete(); db.commit()
    auth.audit("iot.device_delete", u, did)
    return devices(u)


class Cmd(BaseModel):
    command: str  # servo | reboot
    payload: dict | None = None


@router.post("/devices/{did}/command")
def send_command(did: int, c: Cmd, u=Depends(auth.need(MANAGE))):
    if c.command not in ("servo", "reboot"):
        raise HTTPException(400, "command must be servo or reboot")
    if c.command == "servo":
        a = (c.payload or {}).get("angle")
        if not isinstance(a, (int, float)) or not 0 <= a <= 180:
            raise HTTPException(400, "payload.angle must be 0-180")
    with Session() as db:
        if not db.get(Device, did):
            raise HTTPException(404)
        blocked = safety_on() and c.command == "servo"
        x = queue(db, did, c.command, c.payload, "blocked" if blocked else "pending"); db.commit(); out = cdict(x)
    auth.audit("iot.command", u, did, f"{c.command} {c.payload} {'BLOCKED by safety stop' if blocked else ''}")
    if blocked:
        raise HTTPException(423, "Safety stop is engaged - release it first")
    return out


class Stop(BaseModel):
    on: bool


@router.post("/safety-stop")
def safety_stop(b: Stop, u=Depends(auth.need(MANAGE))):
    settings_api.set_setting("iot_safety_stop", b.on)
    with Session() as db:
        for d in db.query(Device).filter(Device.active == True):  # noqa: E712
            queue(db, d.id, "stop" if b.on else "resume")
        db.commit()
    ops_api.notify("SAFETY STOP ENGAGED" if b.on else "Safety stop released", f"by {u['email']}", "critical" if b.on else "info", 0)
    auth.audit("iot.safety_stop", u, None, "ON" if b.on else "OFF")
    return status(u)


@router.get("/status")
def status(u=Depends(auth.need(MANAGE))):
    with Session() as db:
        devs = [ddict(d) for d in db.query(Device)]
        cmds = [cdict(c) for c in db.query(DeviceCommand).order_by(DeviceCommand.id.desc()).limit(30)]
        rd = [{"device_id": r.device_id, "fill_pct": r.fill_pct, "weight_kg": r.weight_kg, "t": fmt(r.created)}
              for r in db.query(SensorReading).order_by(SensorReading.id.desc()).limit(30)]
    return {"safety_stop": safety_on(), "devices": devs, "commands": cmds, "readings": rd, "servo_map": servo_map()}


@router.put("/servo-map")
def set_servo_map(m: dict, u=Depends(auth.need(MANAGE))):
    for k, v in m.items():
        if not isinstance(v, dict) or not isinstance(v.get("angle"), (int, float)) or not 0 <= v["angle"] <= 180:
            raise HTTPException(400, f"{k}: needs angle 0-180")
    if "unknown" not in m:
        raise HTTPException(400, "map needs an 'unknown' entry")
    settings_api.set_setting("iot_servo_map", m)
    auth.audit("iot.servo_map", u, None, json.dumps(m))
    return {"servo_map": servo_map()}


# ---------------- device side ----------------
class Tele(BaseModel):
    fill_pct: float | None = Field(None, ge=0, le=100)
    weight_kg: float | None = Field(None, ge=0, le=100000)


@router.post("/device/telemetry")
def telemetry(t: Tele, dev=Depends(device_auth)):
    if t.fill_pct is None and t.weight_kg is None:
        raise HTTPException(400, "send fill_pct and/or weight_kg")
    with Session() as db:
        db.add(SensorReading(device_id=dev["id"], fill_pct=t.fill_pct, weight_kg=t.weight_kg))
        if dev["bin_id"]:
            b = db.get(Bin, dev["bin_id"])
            if b:
                ops_api.apply_fill(db, b, t.fill_pct, t.weight_kg)
                overload = (t.weight_kg or 0) > b.capacity_kg * 1.1 or (t.fill_pct or 0) >= 98
                if overload and not safety_on():  # bin overflow protection: stop feeding waste into it
                    queue(db, dev["id"], "stop", {"reason": "bin overflow"})
                    ops_api.notify(f"Overflow stop: {b.name}", "Device told to stop (bin overflow)", "critical", 10, db=db)
        db.commit()
    return {"ok": True, "safety_stop": safety_on()}


@router.get("/device/commands")
def poll(dev=Depends(device_auth)):
    with Session() as db:
        cs = db.query(DeviceCommand).filter(DeviceCommand.device_id == dev["id"], DeviceCommand.status == "pending").order_by(DeviceCommand.id).all()
        out = [cdict(c) for c in cs]
        for c in cs:
            c.status = "sent"
        db.commit()
    return {"safety_stop": safety_on(), "commands": out}


@router.post("/device/commands/{cid}/ack")
def ack(cid: int, dev=Depends(device_auth)):
    with Session() as db:
        c = db.get(DeviceCommand, cid)
        if not c or c.device_id != dev["id"]:
            raise HTTPException(404)
        c.status, c.acked = "acked", datetime.now(); db.commit()
    return {"ok": True}


@router.post("/device/classify")
async def classify(file: UploadFile = File(...), dev=Depends(device_auth)):
    img = cv2.imdecode(np.frombuffer(await file.read(), np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(400, "Cannot decode image")
    if safety_on():
        with Session() as db:
            c = queue(db, dev["id"], "stop", {"reason": "safety stop"}, "blocked"); db.commit(); out = cdict(c)
        return {"stop": True, "reason": "safety stop engaged", "command": out}
    t = time.time()
    dets = detector.detect(img)
    models_api.log_inference("iot", len(dets), (time.time() - t) * 1000, None)
    best = max(dets, key=lambda d: d["confidence"]) if dets else None
    mp = servo_map()
    key = "unknown" if (not best or best.get("unknown")) else best["group"]
    target = mp.get(key) or mp["unknown"]
    if best:
        record_rows("iot", [best], None, settings_api.get_setting("default_location"))
    reason = None
    with Session() as db:
        if target.get("route") != "reject" and dev["bin_id"]:
            b = db.get(Bin, dev["bin_id"])
            if b and b.status == "full":
                reason = f"bin '{b.name}' is full"
        c = queue(db, dev["id"], "servo", {"channel": target.get("channel", 0), "angle": target["angle"], "route": target.get("route"),
                                           "label": best and best["label"], "group": best and best["group"]}, "blocked" if reason else "sent")
        db.commit(); out = cdict(c)
    return {"stop": bool(reason), "reason": reason, "command": out, "detection": best and {k: best[k] for k in ("label", "group", "material", "confidence")}}
