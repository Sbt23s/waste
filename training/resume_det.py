import os
from ultralytics import YOLO
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YOLO(os.path.join(root, "runs", "det_taco", "weights", "last.pt")).train(resume=True)
