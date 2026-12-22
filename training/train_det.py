"""Train a waste DETECTOR (boxes) on TACO. Usage: python training/train_det.py [epochs]"""
import sys, os
from ultralytics import YOLO
ep = int(sys.argv[1]) if len(sys.argv) > 1 else 12
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
m = YOLO(os.path.join(root, "backend", "yolov8n.pt"))
m.train(data=os.path.join(root, "data", "tmp", "taco.yaml"), epochs=ep, imgsz=480, batch=8, workers=0, fraction=0.6,
        project=os.path.join(root, "runs"), name="det_taco", exist_ok=True, patience=5, plots=False, amp=False)
