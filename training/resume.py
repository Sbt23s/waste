"""Resume an interrupted classifier run (runs/cls/weights/last.pt) and save models/waste_cls.pt."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ultralytics import YOLO
from train import ROOT, save_best

if __name__ == "__main__":
    YOLO(os.path.join(ROOT, "runs", "cls", "weights", "last.pt")).train(resume=True)
    save_best(os.path.join(ROOT, "runs", "cls"), "waste_cls.pt")
