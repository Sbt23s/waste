"""Fine-tune the waste classifier on the merged dataset (data/cls_dataset_v3), compare with the current model, then install the better one.
Usage: python training/train_v3.py [--epochs 6]"""
import argparse, os, shutil, time
from ultralytics import YOLO

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "cls_dataset_v3")
MODELS, RUNS = os.path.join(ROOT, "models"), os.path.join(ROOT, "runs")
ap = argparse.ArgumentParser(); ap.add_argument("--epochs", type=int, default=6); ap.add_argument("--batch", type=int, default=16)
a = ap.parse_args()
cur = os.path.join(MODELS, "waste_cls.pt")
t0 = time.time()
old = YOLO(cur).val(data=DATA, imgsz=224, batch=32, workers=0, verbose=False, project=RUNS, name="cls_v3_oldval", exist_ok=True)
print("OLD model top1 on merged val:", round(old.top1, 4), "top5:", round(old.top5, 4), flush=True)
m = YOLO(cur)
m.train(data=DATA, epochs=a.epochs, imgsz=224, batch=a.batch, workers=2, project=RUNS, name="cls_v3", exist_ok=True, patience=0, plots=False)
best = os.path.join(RUNS, "cls_v3", "weights", "best.pt")
new = YOLO(best).val(data=DATA, imgsz=224, batch=32, workers=0, verbose=False, project=RUNS, name="cls_v3_newval", exist_ok=True)
print("NEW model top1 on merged val:", round(new.top1, 4), "top5:", round(new.top5, 4), flush=True)
if new.top1 >= old.top1:
    shutil.copy(cur, os.path.join(MODELS, "waste_cls_prev.pt"))
    shutil.copy(best, cur)
    out = YOLO(cur).export(format="onnx", imgsz=224, opset=12, simplify=False, dynamic=False)
    shutil.copy(out, os.path.join(MODELS, "waste_cls.onnx"))
    print("INSTALLED new model + onnx", flush=True)
else:
    print("new model is NOT better; kept the current one", flush=True)
print("DONE minutes:", round((time.time() - t0) / 60, 1), flush=True)
