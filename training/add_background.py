"""Add a 'background' (not waste) class to the classifier so region scanning can reject people, scenery and machinery.

1. downloads two non-waste Kaggle datasets (scenes + faces) and builds the 'background' class
2. copies the existing 9-class train/val split (data/cls_dataset) into data/cls_dataset_bg
3. fine-tunes models/waste_cls.pt -> models/waste_cls.pt (the old file is kept as models/waste_cls_9class.pt)

Run:  python training/add_background.py --epochs 3
Needs KAGGLE_API_TOKEN (same as train.py)."""
import argparse, glob, os, random, shutil
import cv2
import kagglehub
from ultralytics import YOLO

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "cls_dataset")
OUT = os.path.join(ROOT, "data", "cls_dataset_bg")
MODELS = os.path.join(ROOT, "models")
SETS = [("puneet6060/intel-image-classification", 1300), ("jessicali9530/lfw-dataset", 450)]
EXT = (".jpg", ".jpeg", ".png")


def crops(img, n):
    """n random crops (30-100% of the shorter side) so the class also covers partial views."""
    h, w = img.shape[:2]
    out = []
    for _ in range(n):
        s = int(min(h, w) * random.uniform(0.3, 1.0))
        x, y = random.randint(0, w - s), random.randint(0, h - s)
        out.append(cv2.resize(img[y:y + s, x:x + s], (224, 224)))
    return out


def collect():
    imgs = []
    for slug, want in SETS:
        try:
            p = kagglehub.dataset_download(slug)
        except Exception as e:  # keep going with whatever downloads
            print("skip", slug, e); continue
        files = [f for f in glob.glob(os.path.join(p, "**", "*"), recursive=True) if f.lower().endswith(EXT)]
        random.shuffle(files)
        print(slug, len(files), "files, using", want)
        imgs += files[:want]
    return imgs


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--epochs", type=int, default=3); ap.add_argument("--batch", type=int, default=16)
    a = ap.parse_args(); random.seed(5)
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(SRC, OUT)
    files = collect()
    if not files:
        raise SystemExit("no background images downloaded")
    n = 0
    for i, f in enumerate(files):
        img = cv2.imread(f)
        if img is None or min(img.shape[:2]) < 64:
            continue
        split = "val" if i % 8 == 0 else "train"
        d = os.path.join(OUT, split, "background"); os.makedirs(d, exist_ok=True)
        for j, c in enumerate(crops(img, 1 if split == "val" else 2)):
            cv2.imwrite(os.path.join(d, f"bg{i}_{j}.jpg"), c); n += 1
    print("background images written:", n)
    cur = os.path.join(MODELS, "waste_cls.pt")
    keep = os.path.join(MODELS, "waste_cls_9class.pt")
    if not os.path.exists(keep):
        shutil.copy(cur, keep)
    YOLO(keep).train(data=OUT, epochs=a.epochs, imgsz=224, batch=a.batch, workers=2, project=os.path.join(ROOT, "runs"), name="cls_bg", exist_ok=True)
    best = os.path.join(ROOT, "runs", "cls_bg", "weights", "best.pt")
    shutil.copy(best, cur); print("saved", cur)
