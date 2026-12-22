"""Download Kaggle waste datasets, merge them, train a YOLOv8 classifier -> models/waste_cls.pt

Kaggle auth (once): put kaggle.json in ~/.kaggle/ OR set KAGGLE_USERNAME / KAGGLE_KEY env vars.
Usage:  python training/train.py --epochs 15 --per-class 2000
Optional detection training (boxes) on your own YOLO dataset (Roboflow/TACO export):
        python training/train.py --det-data path/to/data.yaml
"""
import argparse, os, random, shutil, glob
import kagglehub
from ultralytics import YOLO

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS = os.getenv("RUNS_DIR", os.path.join(ROOT, "runs"))
MODELS = os.getenv("MODELS_DIR", os.path.join(ROOT, "models"))
DATASETS = ["mostafaabla/garbage-classification", "techsash/waste-classification-data",
            "asdasdasasdas/garbage-classification"]
from labelmap import MAP  # folder name -> unified class
EXT = (".jpg", ".jpeg", ".png")


def build(per_class):
    pool = {}
    for ds in DATASETS:
        try:
            path = kagglehub.dataset_download(ds)
        except Exception as e:
            print("skip", ds, e); continue
        for d, _, files in os.walk(path):
            imgs = [os.path.join(d, f) for f in files if f.lower().endswith(EXT)]
            cls = MAP.get(os.path.basename(d).lower())
            if imgs and cls:
                pool.setdefault(cls, []).extend(imgs)
    out = os.path.join(ROOT, "data", "cls_dataset")
    shutil.rmtree(out, ignore_errors=True)
    for cls, imgs in pool.items():
        random.shuffle(imgs); imgs = imgs[:per_class]; k = int(len(imgs) * 0.85)
        for split, part in (("train", imgs[:k]), ("val", imgs[k:])):
            os.makedirs(os.path.join(out, split, cls), exist_ok=True)
            for i, f in enumerate(part):
                shutil.copy(f, os.path.join(out, split, cls, f"{i}{os.path.splitext(f)[1]}"))
        print(cls, len(imgs))
    return out


def save_best(run_dir, name):
    best = os.path.join(run_dir, "weights", "best.pt")
    dst = os.path.join(MODELS, name)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy(best, dst); print("saved", dst)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=15); ap.add_argument("--per-class", type=int, default=2000)
    ap.add_argument("--imgsz", type=int, default=224); ap.add_argument("--det-data")
    # options used by the web UI (training jobs). Defaults keep the old command-line behaviour unchanged.
    ap.add_argument("--dataset", help="ready folder with train/ and val/ class sub-folders (skips Kaggle download)")
    ap.add_argument("--name", help="run name under runs/ (default: cls / det)")
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--save-as", help="save best weights to models/<this path> (default waste_cls.pt / waste_det.pt)")
    a = ap.parse_args()
    if a.det_data:
        name = a.name or "det"
        YOLO("yolov8n.pt").train(data=a.det_data, epochs=a.epochs, imgsz=640, batch=a.batch, project=RUNS, name=name, exist_ok=True)
        save_best(os.path.join(RUNS, name), a.save_as or "waste_det.pt")
    else:
        name = a.name or "cls"
        data = a.dataset or build(a.per_class)
        YOLO("yolov8n-cls.pt").train(data=data, epochs=a.epochs, imgsz=a.imgsz, workers=2, batch=a.batch, project=RUNS, name=name, exist_ok=True)
        save_best(os.path.join(RUNS, name), a.save_as or "waste_cls.pt")
