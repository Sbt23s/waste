"""Phase 3: dataset module - Kaggle download, upload, labelling, train/val split, duplicate check.
Datasets live in DATA_DIR/datasets/<id>/raw/<class>/*.jpg ; split output in .../split/{train,val}/<class>/."""
import os, re, uuid, shutil, hashlib, random, zipfile, io
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
import auth, jobs
from config import DATA_DIR
from db import Session, Dataset

router = APIRouter(prefix="/api/datasets", tags=["datasets"])
EXT = (".jpg", ".jpeg", ".png", ".bmp", ".webp")
BASE = os.path.join(DATA_DIR, "datasets")
LEGACY = os.path.join(DATA_DIR, "cls_dataset")  # written by training/train.py - treated read-only here
MAX_FILE = 15 * 1024 * 1024


def ds_root(ds):
    return LEGACY if ds.source == "legacy:cls_dataset" else os.path.join(BASE, str(ds.id))


def get_ds(db, did):
    ds = db.get(Dataset, did)
    if not ds:
        raise HTTPException(404, "Dataset not found")
    return ds


def writable(ds):
    if ds.source == "legacy:cls_dataset":
        raise HTTPException(400, "This dataset was built by training/train.py and is read-only here")


def clean_cls(name):
    n = re.sub(r"[^a-z0-9_-]+", "_", (name or "").strip().lower()).strip("_")
    if not n:
        raise HTTPException(400, "Invalid class name")
    return n[:40]


def classes_of(root, ds):
    """{class: count} from raw/ (or from train+val for legacy datasets)."""
    out = {}
    dirs = [os.path.join(root, "raw")] if ds.source != "legacy:cls_dataset" else [os.path.join(root, "train"), os.path.join(root, "val")]
    for d in dirs:
        if not os.path.isdir(d):
            continue
        for c in os.listdir(d):
            cd = os.path.join(d, c)
            if os.path.isdir(cd):
                out[c] = out.get(c, 0) + sum(1 for f in os.listdir(cd) if f.lower().endswith(EXT))
    return out


def split_info(root):
    sp = os.path.join(root, "split") if os.path.isdir(os.path.join(root, "split")) else root
    r = {}
    for s in ("train", "val"):
        d = os.path.join(sp, s)
        if os.path.isdir(d):
            r[s] = sum(len(fs) for _, _, fs in os.walk(d))
    return r


def split_dir(ds):
    root = ds_root(ds)
    if ds.source == "legacy:cls_dataset":
        return root if os.path.isdir(os.path.join(root, "train")) else None
    sp = os.path.join(root, "split")
    return sp if os.path.isdir(os.path.join(sp, "train")) else None


def ddict(ds):
    root = ds_root(ds)
    cl = classes_of(root, ds)
    return {"id": ds.id, "name": ds.name, "source": ds.source, "status": ds.status, "note": ds.note,
            "created": ds.created.strftime("%Y-%m-%d %H:%M"), "classes": cl, "total": sum(cl.values()),
            "split": split_info(root), "readonly": ds.source == "legacy:cls_dataset"}


def save_image(ds, cls, data, orig="img.jpg"):
    """Validate + store one image; returns filename or None."""
    ext = os.path.splitext(orig)[1].lower()
    if ext not in EXT or len(data) > MAX_FILE or len(data) < 100:
        return None
    import cv2, numpy as np
    if cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) is None:
        return None
    d = os.path.join(ds_root(ds), "raw", cls)
    os.makedirs(d, exist_ok=True)
    name = uuid.uuid4().hex[:12] + ext
    with open(os.path.join(d, name), "wb") as f:
        f.write(data)
    return name


@router.get("")
def list_datasets(u=Depends(auth.need("dataset.manage"))):
    with Session() as db:
        if os.path.isdir(LEGACY) and not db.query(Dataset).filter(Dataset.source == "legacy:cls_dataset").first():
            db.add(Dataset(name="train.py dataset (cls_dataset)", source="legacy:cls_dataset", note="Built by training/train.py - read-only"))
            db.commit()
        return [ddict(d) for d in db.query(Dataset).order_by(Dataset.id.desc())]


class New(BaseModel):
    name: str


@router.post("")
def create(b: New, u=Depends(auth.need("dataset.manage"))):
    if not b.name.strip():
        raise HTTPException(400, "Name required")
    with Session() as db:
        ds = Dataset(name=b.name.strip()[:80], source="upload")
        db.add(ds); db.commit()
        os.makedirs(os.path.join(ds_root(ds), "raw"), exist_ok=True)
        out = ddict(ds)
    auth.audit("dataset.create", u, out["id"], b.name)
    return out


@router.delete("/{did}")
def delete(did: int, u=Depends(auth.need("dataset.manage"))):
    with Session() as db:
        ds = get_ds(db, did)
        if ds.source == "legacy:cls_dataset":  # only forget it; never delete the training folder
            db.delete(ds)
        else:
            shutil.rmtree(ds_root(ds), ignore_errors=True)
            db.delete(ds)
        db.commit()
    auth.audit("dataset.delete", u, did)
    return {"ok": True}


@router.get("/{did}")
def one(did: int, u=Depends(auth.need("dataset.manage"))):
    with Session() as db:
        return ddict(get_ds(db, did))


@router.post("/{did}/upload")
async def upload(did: int, label: str = Form(...), files: list[UploadFile] = File(...), u=Depends(auth.need("dataset.manage"))):
    cls = clean_cls(label)
    with Session() as db:
        ds = get_ds(db, did); writable(ds)
        ok = bad = 0
        for f in files:
            data = await f.read()
            if f.filename and f.filename.lower().endswith(".zip"):
                o, b = import_zip(ds, data, cls); ok += o; bad += b
            elif save_image(ds, cls, data, f.filename or "x.jpg"):
                ok += 1
            else:
                bad += 1
        out = ddict(ds)
    auth.audit("dataset.upload", u, did, f"{ok} images -> {cls}")
    return {"saved": ok, "rejected": bad, "dataset": out}


def import_zip(ds, data, default_cls):
    """zip of images; sub-folder name = class (else default_cls). Zip-slip safe: names are never used as paths."""
    ok = bad = 0
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except Exception:
        return 0, 1
    for info in z.infolist():
        if info.is_dir() or info.file_size > MAX_FILE:
            continue
        parts = info.filename.replace("\\", "/").split("/")
        try:
            cls = clean_cls(parts[-2]) if len(parts) > 1 and parts[-2] else default_cls
        except HTTPException:
            cls = default_cls
        if save_image(ds, cls, z.read(info), parts[-1]):
            ok += 1
        else:
            bad += 1
    return ok, bad


@router.get("/{did}/images")
def images(did: int, cls: str, offset: int = 0, limit: int = 60, u=Depends(auth.need("dataset.manage"))):
    with Session() as db:
        ds = get_ds(db, did)
    cls = clean_cls(cls)
    d = os.path.join(ds_root(ds), "raw" if ds.source != "legacy:cls_dataset" else "train", cls)
    fs = sorted(f for f in os.listdir(d) if f.lower().endswith(EXT)) if os.path.isdir(d) else []
    return {"total": len(fs), "files": fs[offset:offset + limit]}


@router.get("/{did}/image")
def image(did: int, cls: str, name: str, u=Depends(auth.need("dataset.manage"))):
    with Session() as db:
        ds = get_ds(db, did)
    p = os.path.join(ds_root(ds), "raw" if ds.source != "legacy:cls_dataset" else "train", clean_cls(cls), os.path.basename(name))
    if not os.path.isfile(p):
        raise HTTPException(404)
    return FileResponse(p)


class Relabel(BaseModel):
    cls: str
    files: list[str]
    to: str | None = None  # None -> delete


@router.post("/{did}/relabel")
def relabel(did: int, b: Relabel, u=Depends(auth.need("dataset.manage"))):
    """Label images: move to another class (or delete when 'to' is empty). Invalidates the split."""
    with Session() as db:
        ds = get_ds(db, did); writable(ds)
        src = os.path.join(ds_root(ds), "raw", clean_cls(b.cls))
        dst = os.path.join(ds_root(ds), "raw", clean_cls(b.to)) if b.to else None
        n = 0
        if dst:
            os.makedirs(dst, exist_ok=True)
        for f in b.files:
            f = os.path.basename(f)
            p = os.path.join(src, f)
            if not os.path.isfile(p):
                continue
            if dst:
                shutil.move(p, os.path.join(dst, f))
            else:
                os.remove(p)
            n += 1
        shutil.rmtree(os.path.join(ds_root(ds), "split"), ignore_errors=True)
        out = ddict(ds)
    auth.audit("dataset.relabel", u, did, f"{n} files {b.cls}->{b.to}")
    return {"changed": n, "dataset": out}


class Rename(BaseModel):
    old: str
    new: str | None = None  # None -> delete class


@router.post("/{did}/class")
def rename_class(did: int, b: Rename, u=Depends(auth.need("dataset.manage"))):
    with Session() as db:
        ds = get_ds(db, did); writable(ds)
        root = os.path.join(ds_root(ds), "raw")
        old = os.path.join(root, clean_cls(b.old))
        if not os.path.isdir(old):
            raise HTTPException(404, "Class not found")
        if b.new:
            new = os.path.join(root, clean_cls(b.new))
            os.makedirs(new, exist_ok=True)
            for f in os.listdir(old):
                shutil.move(os.path.join(old, f), os.path.join(new, f))
        shutil.rmtree(old, ignore_errors=True)
        shutil.rmtree(os.path.join(ds_root(ds), "split"), ignore_errors=True)
        return ddict(ds)


# ---------------- duplicates ----------------
def dup_groups(ds):
    seen, groups = {}, []
    raw = os.path.join(ds_root(ds), "raw")
    for c in sorted(os.listdir(raw)) if os.path.isdir(raw) else []:
        for f in sorted(os.listdir(os.path.join(raw, c))):
            p = os.path.join(raw, c, f)
            h = hashlib.md5(open(p, "rb").read()).hexdigest()
            seen.setdefault(h, []).append((c, f))
    return [v for v in seen.values() if len(v) > 1]


@router.get("/{did}/duplicates")
def duplicates(did: int, u=Depends(auth.need("dataset.manage"))):
    with Session() as db:
        ds = get_ds(db, did)
    g = dup_groups(ds)
    return {"groups": [[{"cls": c, "file": f} for c, f in grp] for grp in g[:200]], "duplicate_files": sum(len(x) - 1 for x in g)}


@router.post("/{did}/duplicates/remove")
def remove_dups(did: int, u=Depends(auth.need("dataset.manage"))):
    with Session() as db:
        ds = get_ds(db, did); writable(ds)
        n = 0
        for grp in dup_groups(ds):
            for c, f in grp[1:]:
                os.remove(os.path.join(ds_root(ds), "raw", c, f)); n += 1
        shutil.rmtree(os.path.join(ds_root(ds), "split"), ignore_errors=True)
        out = ddict(ds)
    auth.audit("dataset.dedupe", u, did, f"{n} removed")
    return {"removed": n, "dataset": out}


# ---------------- split ----------------
class Split(BaseModel):
    val_ratio: float = 0.15
    seed: int = 42
    remove_duplicates: bool = True


@router.post("/{did}/split")
def split(did: int, b: Split, u=Depends(auth.need("dataset.manage"))):
    if not 0.05 <= b.val_ratio <= 0.5:
        raise HTTPException(400, "val_ratio must be between 0.05 and 0.5")
    with Session() as db:
        ds = get_ds(db, did); writable(ds)
        raw = os.path.join(ds_root(ds), "raw")
        cl = classes_of(ds_root(ds), ds)
        if len(cl) < 2 or any(n < 2 for n in cl.values()):
            raise HTTPException(400, "Need at least 2 classes with >= 2 images each")
        if b.remove_duplicates:
            for grp in dup_groups(ds):
                for c, f in grp[1:]:
                    os.remove(os.path.join(raw, c, f))
        out = os.path.join(ds_root(ds), "split")
        shutil.rmtree(out, ignore_errors=True)
        rnd = random.Random(b.seed)
        for c in cl:
            fs = sorted(os.listdir(os.path.join(raw, c))); rnd.shuffle(fs)
            k = max(1, int(len(fs) * b.val_ratio))
            for part, items in (("val", fs[:k]), ("train", fs[k:])):
                os.makedirs(os.path.join(out, part, c), exist_ok=True)
                for f in items:
                    shutil.copy2(os.path.join(raw, c, f), os.path.join(out, part, c, f))
        res = ddict(ds)
    auth.audit("dataset.split", u, did, f"val={b.val_ratio}")
    return res


# ---------------- Kaggle ----------------
class Kaggle(BaseModel):
    slug: str  # owner/dataset-name


def _label_map():
    import importlib.util
    from config import ROOT
    try:
        spec = importlib.util.spec_from_file_location("labelmap", os.path.join(ROOT, "training", "labelmap.py"))
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        return m.MAP
    except Exception:
        return {}


def import_tree(ds_id, root, jid=None):
    """Copy images found under root into raw/<folder-name>/ (folder name = class). Uses train.py's MAP when it matches."""
    MAP = _label_map()
    with Session() as db:
        ds = get_ds(db, ds_id)
        files = [(d, f) for d, _, fs in os.walk(root) for f in fs if f.lower().endswith(EXT)]
        n = 0
        for i, (d, f) in enumerate(files):
            cls = os.path.basename(d).lower()
            cls = MAP.get(cls, cls)
            if re.fullmatch(r"[a-z0-9_ -]+", cls) is None or cls in ("train", "test", "val", "images", "data"):
                continue
            try:
                if save_image(ds, clean_cls(cls), open(os.path.join(d, f), "rb").read(), f):
                    n += 1
            except HTTPException:
                pass
            if jid and i % 50 == 0:
                jobs.update(jid, progress=50 + 49 * i / max(1, len(files)), message=f"importing {i}/{len(files)}")
    return n


def _kaggle_job(jid, ds_id, slug):
    import kagglehub
    jobs.update(jid, message="downloading from Kaggle (needs KAGGLE_USERNAME/KAGGLE_KEY or ~/.kaggle/kaggle.json)", progress=5)
    try:
        path = kagglehub.dataset_download(slug)
        jobs.update(jid, message="importing images", progress=50)
        n = import_tree(ds_id, path, jid)
    except Exception:
        with Session() as db:
            d = db.get(Dataset, ds_id)
            if d:
                d.status = "failed"; db.commit()
        raise
    with Session() as db:
        d = db.get(Dataset, ds_id)
        d.status = "ready"; db.commit()
    return {"imported": n}


@router.post("/kaggle")
def kaggle(b: Kaggle, u=Depends(auth.need("dataset.manage"))):
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", b.slug.strip()):
        raise HTTPException(400, "Slug must look like owner/dataset-name")
    with Session() as db:
        ds = Dataset(name=b.slug.strip(), source="kaggle:" + b.slug.strip(), status="downloading")
        db.add(ds); db.commit(); did = ds.id
        os.makedirs(os.path.join(ds_root(ds), "raw"), exist_ok=True)
    jid = jobs.create("kaggle", {"slug": b.slug}, did, u)
    jobs.run_thread(jid, _kaggle_job, did, b.slug.strip())
    auth.audit("dataset.kaggle", u, did, b.slug)
    return {"job_id": jid, "dataset_id": did}


@router.get("/jobs/{jid}")
def job(jid: int, u=Depends(auth.need("dataset.manage"))):
    j = jobs.get(jid)
    if not j:
        raise HTTPException(404)
    return j
