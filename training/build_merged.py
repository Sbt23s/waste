"""Merge every waste image folder we have into ONE classification dataset (train/ and val/ per class), removing duplicate files.

Sources (all optional, skipped if the folder is missing):
  - data/cls_dataset_bg       the dataset used for the current model (3 Kaggle sets + 'background')
  - data/mwcd                 Merged Waste Classification Dataset (MWCD)
  - data/kaggle_cache/.../garbage-classification-v2/.../original
Usage: python training/build_merged.py [--cap 1800] [--out data/cls_dataset_v3]
"""
import argparse, hashlib, os, random, shutil, sys, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from labelmap import MAP

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXT = (".jpg", ".jpeg", ".png")
EXTRA = {"battery": "ewaste", "ewaste": "ewaste", "background": "background", "textile": "textile", "trash": "trash"}


def cls_of(folder):
    f = folder.lower()
    return EXTRA.get(f) or MAP.get(f)


def collect():
    roots = [os.path.join(ROOT, "data", "cls_dataset_bg"), os.path.join(ROOT, "data", "mwcd")]
    roots += glob.glob(os.path.join(ROOT, "data", "kaggle_cache", "datasets", "sumn2u", "garbage-classification-v2", "versions", "*", "original"))
    pool, seen, stats = {}, set(), {}
    for r in roots:
        if not os.path.isdir(r):
            continue
        n_new = n_dup = 0
        for d, _, files in os.walk(r):
            c = cls_of(os.path.basename(d))
            if not c:
                continue
            for f in files:
                if not f.lower().endswith(EXT):
                    continue
                p = os.path.join(d, f)
                try:
                    h = hashlib.md5(open(p, "rb").read()).hexdigest()
                except OSError:
                    continue
                if h in seen:
                    n_dup += 1; continue
                seen.add(h); pool.setdefault(c, []).append(p); n_new += 1
        stats[r] = (n_new, n_dup)
        print(f"{os.path.relpath(r, ROOT)}: {n_new} new images, {n_dup} duplicates skipped", flush=True)
    return pool


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cap", type=int, default=1800, help="max images per class (train+val)")
    ap.add_argument("--bg-cap", type=int, default=1200)
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "cls_dataset_v3"))
    a = ap.parse_args()
    random.seed(7)
    pool = collect()
    shutil.rmtree(a.out, ignore_errors=True)
    for c, imgs in sorted(pool.items()):
        random.shuffle(imgs)
        imgs = imgs[:a.bg_cap if c == "background" else a.cap]
        k = int(len(imgs) * 0.88)
        for split, part in (("train", imgs[:k]), ("val", imgs[k:])):
            os.makedirs(os.path.join(a.out, split, c), exist_ok=True)
            for i, f in enumerate(part):
                shutil.copy(f, os.path.join(a.out, split, c, f"{i}{os.path.splitext(f)[1].lower()}"))
        print(f"{c:11s} total {len(pool[c]):6d}  used {len(imgs):5d}  (train {k}, val {len(imgs) - k})", flush=True)
    print("DONE", a.out, flush=True)
