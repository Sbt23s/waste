"""Phase 9: waste operations - bins, collections, recycling records, schedules, notifications."""
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
import auth, settings_api
from db import Session, Bin, Collection, RecyclingRecord, Schedule, Notification, Setting

router = APIRouter(prefix="/api/ops", tags=["ops"])
VIEW, MANAGE = "ops.view", "ops.manage"
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
fmt = lambda d: d and d.strftime("%Y-%m-%d %H:%M")


def notify(title, body=None, level="info", dedupe_minutes=60, db=None):
    """Create a notification unless an identical unread one was created recently.
    Pass the caller's open session as `db` when inside a transaction (a second writer would lock SQLite)."""
    own = db is None
    db = db or Session()
    try:
        since = datetime.now() - timedelta(minutes=dedupe_minutes)
        if db.query(Notification).filter(Notification.title == title, Notification.read == False, Notification.created >= since).first():  # noqa: E712
            return
        db.add(Notification(title=title[:150], body=(body or "")[:500], level=level))
        if own:
            db.commit()
    finally:
        if own:
            db.close()


def apply_fill(db, b, fill=None, weight=None):
    """Update a bin's sensor values and raise an alert when it is (nearly) full."""
    if fill is not None:
        b.fill_pct = max(0.0, min(100.0, float(fill)))
    if weight is not None:
        b.weight_kg = max(0.0, float(weight))
    b.updated = datetime.now()
    limit = float(settings_api.get_setting("bin_alert_pct"))
    if b.status != "maintenance":
        b.status = "full" if b.fill_pct >= limit else "ok"
    if b.status == "full":
        notify(f"Bin full: {b.name}", f"{b.name} at {b.location} is {b.fill_pct:.0f}% full - schedule a collection.",
               "critical" if b.fill_pct >= 95 else "warn", db=db)


# ---------------- bins ----------------
class BinIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    location: str = Field("", max_length=80)
    grp: str = "Biodegradable"
    capacity_kg: float = Field(100, gt=0)
    fill_pct: float = Field(0, ge=0, le=100)
    weight_kg: float = Field(0, ge=0)
    status: str = "ok"


def bdict(b):
    return {"id": b.id, "name": b.name, "location": b.location, "grp": b.grp, "capacity_kg": b.capacity_kg, "fill_pct": b.fill_pct,
            "weight_kg": b.weight_kg, "status": b.status, "updated": fmt(b.updated)}


@router.get("/bins")
def bins(u=Depends(auth.need(VIEW))):
    with Session() as db:
        return [bdict(b) for b in db.query(Bin).order_by(Bin.id)]


@router.post("/bins")
def add_bin(b: BinIn, u=Depends(auth.need(MANAGE))):
    with Session() as db:
        x = Bin(**b.model_dump()); db.add(x); db.flush()
        apply_fill(db, x, b.fill_pct, b.weight_kg); db.commit()
        auth.audit("bin.create", u, x.id, b.name)
    return bins(u)


@router.put("/bins/{bid}")
def edit_bin(bid: int, b: BinIn, u=Depends(auth.need(MANAGE))):
    with Session() as db:
        x = db.get(Bin, bid)
        if not x:
            raise HTTPException(404)
        for k, v in b.model_dump().items():
            setattr(x, k, v)
        apply_fill(db, x, b.fill_pct, b.weight_kg); db.commit()
    return bins(u)


@router.delete("/bins/{bid}")
def del_bin(bid: int, u=Depends(auth.need(MANAGE))):
    with Session() as db:
        if db.query(Collection).filter(Collection.bin_id == bid).count():
            raise HTTPException(400, "Bin has collection history - set it to maintenance instead of deleting")
        db.query(Schedule).filter(Schedule.bin_id == bid).delete()
        db.query(Bin).filter(Bin.id == bid).delete(); db.commit()
    auth.audit("bin.delete", u, bid)
    return bins(u)


# ---------------- collections ----------------
class ColIn(BaseModel):
    bin_id: int
    collector: str = Field("", max_length=80)
    weight_kg: float = Field(0, ge=0)
    notes: str = Field("", max_length=300)


@router.get("/collections")
def collections(u=Depends(auth.need(VIEW))):
    with Session() as db:
        names = {b.id: b.name for b in db.query(Bin)}
        return [{"id": c.id, "bin_id": c.bin_id, "bin": names.get(c.bin_id), "collector": c.collector, "weight_kg": c.weight_kg,
                 "notes": c.notes, "collected": fmt(c.collected)} for c in db.query(Collection).order_by(Collection.id.desc()).limit(200)]


@router.post("/collections")
def add_collection(c: ColIn, u=Depends(auth.need(MANAGE))):
    """Logging a collection empties the bin."""
    with Session() as db:
        b = db.get(Bin, c.bin_id)
        if not b:
            raise HTTPException(400, "Unknown bin")
        db.add(Collection(**c.model_dump()))
        b.fill_pct, b.weight_kg = 0, 0
        if b.status == "full":
            b.status = "ok"
        b.updated = datetime.now(); db.commit()
    return collections(u)


@router.delete("/collections/{cid}")
def del_collection(cid: int, u=Depends(auth.need(MANAGE))):
    with Session() as db:
        db.query(Collection).filter(Collection.id == cid).delete(); db.commit()
    return collections(u)


# ---------------- recycling ----------------
class RecIn(BaseModel):
    material: str = Field(min_length=1, max_length=30)
    weight_kg: float = Field(gt=0)
    facility: str = Field("", max_length=120)
    revenue: float = Field(0, ge=0)


@router.get("/recycling")
def recycling(u=Depends(auth.need(VIEW))):
    with Session() as db:
        return [{"id": r.id, "material": r.material, "weight_kg": r.weight_kg, "facility": r.facility, "revenue": r.revenue,
                 "recycled": fmt(r.recycled)} for r in db.query(RecyclingRecord).order_by(RecyclingRecord.id.desc()).limit(200)]


@router.post("/recycling")
def add_rec(r: RecIn, u=Depends(auth.need(MANAGE))):
    with Session() as db:
        db.add(RecyclingRecord(**r.model_dump())); db.commit()
    return recycling(u)


@router.delete("/recycling/{rid}")
def del_rec(rid: int, u=Depends(auth.need(MANAGE))):
    with Session() as db:
        db.query(RecyclingRecord).filter(RecyclingRecord.id == rid).delete(); db.commit()
    return recycling(u)


# ---------------- schedules ----------------
class SchIn(BaseModel):
    bin_id: int | None = None
    title: str = Field(min_length=1, max_length=120)
    weekday: int = Field(0, ge=0, le=6)
    at: str = Field("09:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    assignee: str = Field("", max_length=80)
    active: bool = True


def sdict(s, names):
    return {"id": s.id, "bin_id": s.bin_id, "bin": names.get(s.bin_id), "title": s.title, "weekday": s.weekday, "day": DAYS[s.weekday],
            "at": s.at, "assignee": s.assignee, "active": bool(s.active)}


@router.get("/schedules")
def schedules(u=Depends(auth.need(VIEW))):
    with Session() as db:
        names = {b.id: b.name for b in db.query(Bin)}
        return [sdict(s, names) for s in db.query(Schedule).order_by(Schedule.weekday, Schedule.at)]


@router.post("/schedules")
def add_sched(s: SchIn, u=Depends(auth.need(MANAGE))):
    with Session() as db:
        db.add(Schedule(**s.model_dump())); db.commit()
    return schedules(u)


@router.put("/schedules/{sid}")
def edit_sched(sid: int, s: SchIn, u=Depends(auth.need(MANAGE))):
    with Session() as db:
        x = db.get(Schedule, sid)
        if not x:
            raise HTTPException(404)
        for k, v in s.model_dump().items():
            setattr(x, k, v)
        db.commit()
    return schedules(u)


@router.delete("/schedules/{sid}")
def del_sched(sid: int, u=Depends(auth.need(MANAGE))):
    with Session() as db:
        db.query(Schedule).filter(Schedule.id == sid).delete(); db.commit()
    return schedules(u)


def schedule_notifications():
    """Notify (once per day per schedule) when a schedule's time today has been reached."""
    now = datetime.now()
    with Session() as db:
        due = [s for s in db.query(Schedule).filter(Schedule.active == True, Schedule.weekday == now.weekday()) if s.at <= now.strftime("%H:%M")]  # noqa: E712
        for s in due:
            key = f"sched_notified_{s.id}"
            m = db.get(Setting, key)
            if m and m.value == now.strftime("%Y-%m-%d"):
                continue
            if m:
                m.value = now.strftime("%Y-%m-%d")
            else:
                db.add(Setting(key=key, value=now.strftime("%Y-%m-%d")))
            db.add(Notification(title=f"Collection due: {s.title}", body=f"Scheduled {DAYS[s.weekday]} {s.at}" + (f" - {s.assignee}" if s.assignee else ""), level="info"))
        db.commit()


# ---------------- notifications ----------------
@router.get("/notifications")
def notifications(u=Depends(auth.need(VIEW))):
    schedule_notifications()
    with Session() as db:
        q = db.query(Notification).order_by(Notification.id.desc()).limit(100).all()
        return {"unread": db.query(Notification).filter(Notification.read == False).count(),  # noqa: E712
                "items": [{"id": n.id, "title": n.title, "body": n.body, "level": n.level, "read": bool(n.read), "created": fmt(n.created)} for n in q]}


@router.post("/notifications/read")
def mark_read(ids: list[int] | None = None, u=Depends(auth.need(VIEW))):
    with Session() as db:
        q = db.query(Notification)
        if ids:
            q = q.filter(Notification.id.in_(ids))
        q.update({"read": True}, synchronize_session=False); db.commit()
    return notifications(u)


@router.get("/overview")
def overview(u=Depends(auth.need(VIEW))):
    with Session() as db:
        bs = db.query(Bin).all()
        since = datetime.now() - timedelta(days=30)
        col_kg = db.query(func.coalesce(func.sum(Collection.weight_kg), 0)).filter(Collection.collected >= since).scalar()
        rec = dict(db.query(RecyclingRecord.material, func.sum(RecyclingRecord.weight_kg)).filter(RecyclingRecord.recycled >= since).group_by(RecyclingRecord.material).all())
        rev = db.query(func.coalesce(func.sum(RecyclingRecord.revenue), 0)).filter(RecyclingRecord.recycled >= since).scalar()
    return {"bins": len(bs), "full": sum(1 for b in bs if b.status == "full"), "maintenance": sum(1 for b in bs if b.status == "maintenance"),
            "avg_fill": round(sum(b.fill_pct for b in bs) / len(bs), 1) if bs else 0, "collected_kg_30d": round(col_kg or 0, 1),
            "recycled_kg_30d": {k: round(v or 0, 1) for k, v in rec.items()}, "revenue_30d": round(rev or 0, 2)}
