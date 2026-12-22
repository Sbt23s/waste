import os
from datetime import datetime
from sqlalchemy import create_engine, text, inspect, Column, Integer, String, Float, DateTime, ForeignKey, Boolean, Text, LargeBinary
from sqlalchemy.orm import declarative_base, sessionmaker
from config import ROOT, DATA_DIR

Base = declarative_base()


class Detection(Base):
    __tablename__ = "detections"
    id = Column(Integer, primary_key=True)
    created = Column(DateTime, default=datetime.now, index=True)
    source = Column(String(20))
    label = Column(String(60))
    grp = Column(String(40))
    material = Column(String(20))
    confidence = Column(Float)
    # phase 6-8 columns (added to old tables automatically by ensure_columns)
    user_id = Column(Integer, nullable=True, index=True)
    location = Column(String(80), nullable=True, index=True)
    plastic_type = Column(String(30), nullable=True)
    paper_type = Column(String(30), nullable=True)
    condition = Column(String(20), nullable=True)
    contamination = Column(String(20), nullable=True)
    recyclable = Column(Boolean, nullable=True)
    hazardous = Column(Boolean, nullable=True)
    size = Column(String(12), nullable=True)
    quality = Column(Float, nullable=True)
    unknown = Column(Boolean, nullable=True)
    track_id = Column(Integer, nullable=True)
    run_id = Column(String(20), nullable=True)


class Camera(Base):
    __tablename__ = "cameras"
    id = Column(Integer, primary_key=True)
    name = Column(String(80))
    url = Column(String(500))


class Role(Base):
    __tablename__ = "roles"
    id = Column(Integer, primary_key=True)
    name = Column(String(40), unique=True)
    label = Column(String(60))


class Permission(Base):
    __tablename__ = "permissions"
    id = Column(Integer, primary_key=True)
    code = Column(String(60), unique=True)


class RolePermission(Base):
    __tablename__ = "role_permissions"
    id = Column(Integer, primary_key=True)
    role_id = Column(Integer, ForeignKey("roles.id"))
    permission_id = Column(Integer, ForeignKey("permissions.id"))


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String(80))
    email = Column(String(120), unique=True, index=True)
    password = Column(String(300))
    role_id = Column(Integer, ForeignKey("roles.id"))
    active = Column(Boolean, default=True)
    created = Column(DateTime, default=datetime.now)
    last_login = Column(DateTime, nullable=True)


# ---------------- phase 2: settings + categories ----------------
class Setting(Base):
    __tablename__ = "settings"
    key = Column(String(80), primary_key=True)
    value = Column(Text)


class WasteCategory(Base):
    __tablename__ = "waste_categories"
    id = Column(Integer, primary_key=True)
    name = Column(String(60))
    keywords = Column(Text)  # comma separated
    grp = Column(String(40))
    material = Column(String(30))
    tip = Column(String(300))
    recyclable = Column(Boolean, default=True)
    hazardous = Column(Boolean, default=False)
    active = Column(Boolean, default=True)
    position = Column(Integer, default=0)


# ---------------- phase 3-5: datasets, jobs, models ----------------
class Dataset(Base):
    __tablename__ = "datasets"
    id = Column(Integer, primary_key=True)
    name = Column(String(80))
    source = Column(String(200))  # kaggle slug / 'upload'
    kind = Column(String(10), default="cls")  # cls (folders per class) | det (yolo data.yaml)
    status = Column(String(20), default="ready")
    note = Column(String(300), nullable=True)
    created = Column(DateTime, default=datetime.now)


class Job(Base):
    __tablename__ = "jobs"
    id = Column(Integer, primary_key=True)
    kind = Column(String(20), index=True)  # kaggle | train_cls | train_det
    status = Column(String(20), default="queued")  # queued running done failed cancelled
    progress = Column(Float, default=0)
    message = Column(String(300), nullable=True)
    params = Column(Text, nullable=True)
    result = Column(Text, nullable=True)
    dataset_id = Column(Integer, nullable=True)
    pid = Column(Integer, nullable=True)
    user_id = Column(Integer, nullable=True)
    created = Column(DateTime, default=datetime.now)
    started = Column(DateTime, nullable=True)
    finished = Column(DateTime, nullable=True)


class ModelVersion(Base):
    __tablename__ = "model_versions"
    id = Column(Integer, primary_key=True)
    name = Column(String(80))
    kind = Column(String(5))  # cls | det
    path = Column(String(400))  # relative to MODELS_DIR
    job_id = Column(Integer, nullable=True)
    metrics = Column(Text, nullable=True)
    notes = Column(String(300), nullable=True)
    sha = Column(String(40), nullable=True, index=True)
    active = Column(Boolean, default=False)
    created = Column(DateTime, default=datetime.now)
    activated = Column(DateTime, nullable=True)


class InferenceLog(Base):
    __tablename__ = "inference_logs"
    id = Column(Integer, primary_key=True)
    created = Column(DateTime, default=datetime.now, index=True)
    model = Column(String(80))
    source = Column(String(20))
    n_det = Column(Integer)
    latency_ms = Column(Float)
    user_id = Column(Integer, nullable=True)


# ---------------- phase 7: tracking ----------------
class TrackRun(Base):
    __tablename__ = "track_runs"
    id = Column(String(20), primary_key=True)
    name = Column(String(120))
    status = Column(String(20), default="running")
    progress = Column(Float, default=0)
    line_pos = Column(Float, default=0.5)
    counts = Column(Text, nullable=True)  # json {category: n}
    total = Column(Integer, default=0)
    user_id = Column(Integer, nullable=True)
    created = Column(DateTime, default=datetime.now)


# ---------------- phase 9: waste operations ----------------
class Bin(Base):
    __tablename__ = "bins"
    id = Column(Integer, primary_key=True)
    name = Column(String(80))
    location = Column(String(80), index=True)
    grp = Column(String(40))
    capacity_kg = Column(Float, default=100)
    fill_pct = Column(Float, default=0)
    weight_kg = Column(Float, default=0)
    status = Column(String(20), default="ok")  # ok | full | maintenance
    updated = Column(DateTime, default=datetime.now)


class Collection(Base):
    __tablename__ = "collections"
    id = Column(Integer, primary_key=True)
    bin_id = Column(Integer, ForeignKey("bins.id"))
    collector = Column(String(80))
    weight_kg = Column(Float, default=0)
    notes = Column(String(300), nullable=True)
    collected = Column(DateTime, default=datetime.now, index=True)


class RecyclingRecord(Base):
    __tablename__ = "recycling_records"
    id = Column(Integer, primary_key=True)
    material = Column(String(30))
    weight_kg = Column(Float, default=0)
    facility = Column(String(120))
    revenue = Column(Float, default=0)
    recycled = Column(DateTime, default=datetime.now, index=True)


class Schedule(Base):
    __tablename__ = "schedules"
    id = Column(Integer, primary_key=True)
    bin_id = Column(Integer, ForeignKey("bins.id"), nullable=True)
    title = Column(String(120))
    weekday = Column(Integer, default=0)  # 0=Mon
    at = Column(String(5), default="09:00")
    assignee = Column(String(80), nullable=True)
    active = Column(Boolean, default=True)


class Notification(Base):
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True)
    title = Column(String(150))
    body = Column(String(500), nullable=True)
    level = Column(String(10), default="info")  # info warn critical
    read = Column(Boolean, default=False)
    created = Column(DateTime, default=datetime.now, index=True)


# ---------------- phase 10: IoT ----------------
class Device(Base):
    __tablename__ = "devices"
    id = Column(Integer, primary_key=True)
    name = Column(String(80))
    kind = Column(String(20), default="esp32")  # esp32 | raspberry_pi | other
    api_key = Column(String(64), unique=True, index=True)
    bin_id = Column(Integer, ForeignKey("bins.id"), nullable=True)
    active = Column(Boolean, default=True)
    last_seen = Column(DateTime, nullable=True)
    created = Column(DateTime, default=datetime.now)


class DeviceCommand(Base):
    __tablename__ = "device_commands"
    id = Column(Integer, primary_key=True)
    device_id = Column(Integer, ForeignKey("devices.id"), index=True)
    command = Column(String(30))  # servo | stop | resume | reboot
    payload = Column(String(300), nullable=True)  # json
    status = Column(String(12), default="pending")  # pending sent acked blocked
    created = Column(DateTime, default=datetime.now)
    acked = Column(DateTime, nullable=True)


class SensorReading(Base):
    __tablename__ = "sensor_readings"
    id = Column(Integer, primary_key=True)
    device_id = Column(Integer, ForeignKey("devices.id"), index=True)
    fill_pct = Column(Float, nullable=True)
    weight_kg = Column(Float, nullable=True)
    created = Column(DateTime, default=datetime.now, index=True)


# ---------------- phase 11: audit ----------------
class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True)
    created = Column(DateTime, default=datetime.now, index=True)
    user_id = Column(Integer, nullable=True)
    user = Column(String(120), nullable=True)
    action = Column(String(60), index=True)
    target = Column(String(120), nullable=True)
    detail = Column(String(500), nullable=True)
    ip = Column(String(45), nullable=True)


class ScanRecord(Base):
    """One uploaded image + its full result, so past scans can be re-opened from the Image page."""
    __tablename__ = "scan_records"
    id = Column(Integer, primary_key=True)
    created = Column(DateTime, default=datetime.now, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    user = Column(String(120), nullable=True)
    filename = Column(String(255), nullable=True)
    source = Column(String(10), default="image", index=True)
    total = Column(Integer, default=0)
    bio = Column(Integer, default=0)
    dry = Column(Integer, default=0)
    ms = Column(Integer, default=0)
    result = Column(Text, nullable=True)  # JSON: detections (with thumbs) + summary
    image_data = Column(LargeBinary, nullable=True)  # annotated JPEG kept in the DB on serverless hosts (no disk)


def ensure_columns(eng):
    """create_all() never alters existing tables; add any columns introduced after a table was first created."""
    insp = inspect(eng)
    for t in Base.metadata.sorted_tables:
        if not insp.has_table(t.name):
            continue
        have = {c["name"] for c in insp.get_columns(t.name)}
        for c in t.columns:
            if c.name not in have:
                typ = c.type.compile(dialect=eng.dialect)
                with eng.begin() as cn:
                    cn.execute(text(f'ALTER TABLE {t.name} ADD COLUMN {c.name} {typ} NULL'))
                print(f"[db] added column {t.name}.{c.name}")


def _make():
    # Set DATABASE_URL like: mysql+pymysql://root:PASSWORD@localhost:3306/waste_ai
    url = os.getenv("DATABASE_URL", "mysql+pymysql://root:@localhost:3306/waste_ai")
    if url.startswith(("postgres://", "postgresql://")):  # Neon / any Postgres: use the psycopg2 driver
        url = "postgresql+psycopg2://" + url.split("://", 1)[1]
    try:
        if url.startswith("mysql"):
            base, dbname = url.rsplit("/", 1)
            tmp = create_engine(base + "/", isolation_level="AUTOCOMMIT")
            with tmp.connect() as c:
                c.execute(text(f"CREATE DATABASE IF NOT EXISTS `{dbname}` CHARACTER SET utf8mb4"))
        kw = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {}
        if os.getenv("VERCEL"):  # serverless: no long-lived pool (Neon closes idle connections)
            from sqlalchemy.pool import NullPool
            kw["poolclass"] = NullPool
        eng = create_engine(url, pool_pre_ping=True, **kw)
        eng.connect().close()
        print("[db] connected:", eng.dialect.name)
    except Exception as e:
        print("[db] database unavailable (", str(e)[:120], ") -> falling back to SQLite. Set DATABASE_URL.")
        eng = create_engine("sqlite:///" + os.path.join(DATA_DIR, "waste.db"), connect_args={"check_same_thread": False})
    Base.metadata.create_all(eng)
    ensure_columns(eng)
    return eng


engine = _make()
Session = sessionmaker(engine)
