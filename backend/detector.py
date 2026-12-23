import os, threading
import cv2
import numpy as np
from categories import map_label, COLORS
from richclass import enrich
from config import ROOT, MODELS_DIR as MODELS


class MLUnavailable(RuntimeError):
    """Raised when the AI engine (ultralytics/torch) is not installed, e.g. on a serverless deployment."""


class WasteDetector:
    """YOLO detector (boxes) + optional YOLO-cls classifier trained on Kaggle (crop refinement)."""

    """Models are loaded lazily (first detection) so the server starts fast and uses little RAM when idle."""

    def __init__(self):
        self.lock = threading.RLock()
        self.conf = 0.25
        self.unknown_below = 0.35  # detections under this confidence are flagged 'unknown' (phase 6)
        self.det = self.cls = None
        self.loaded = False
        self.refresh_paths()

    def refresh_paths(self):
        self.det_path = os.path.join(MODELS, "waste_det.pt")
        self.cls_path = os.path.join(MODELS, "waste_cls.pt")
        self.cls_onnx = os.path.join(MODELS, "waste_cls.onnx")
        custom_onnx = os.path.join(MODELS, "waste_det.onnx")  # a waste-trained detector exported for the online (ONNX) deployment
        self.det_onnx = custom_onnx if os.path.exists(custom_onnx) else os.path.join(MODELS, "yolov8n.onnx")
        self.custom_det = os.path.exists(self.det_path) or os.path.exists(custom_onnx)
        self.has_cls = os.path.exists(self.cls_path) or os.path.exists(self.cls_onnx)

    def reload(self):
        """Drop loaded models; they are re-read from models/ on next use (used after activate / rollback)."""
        with self.lock:
            self.det = self.cls = None
            self.loaded = False
            self.refresh_paths()

    def _load(self):
        if self.loaded:
            return
        try:
            from ultralytics import YOLO
        except ImportError:  # serverless host without torch: use the ONNX models if they are bundled
            try:
                from onnx_engine import OnnxDet, OnnxCls
            except ImportError:
                raise MLUnavailable("The AI detection engine is not installed on this deployment.")
            if not os.path.exists(self.det_onnx):
                raise MLUnavailable("No ONNX detector bundled.")
            self.det = OnnxDet(self.det_onnx)
            self.cls = OnnxCls(self.cls_onnx) if os.path.exists(self.cls_onnx) else None
            self.loaded = True
            return
        self.det = YOLO(self.det_path if self.custom_det else os.path.join(os.path.dirname(os.path.abspath(__file__)), "yolov8n.pt"))
        self.cls = YOLO(self.cls_path) if os.path.exists(self.cls_path) else None
        self.loaded = True

    def info(self):
        return {"detector": "custom waste_det.pt" if self.custom_det else "yolov8n (COCO pretrained)",
                "classifier": "waste_cls.pt (Kaggle-trained)" if self.has_cls else "none (run training/train.py)",
                "loaded": self.loaded, "conf": self.conf}

    @staticmethod
    def fix_paper(name, crop):
        """The classifier often calls plain white / printed paper 'cardboard'. Real cardboard is brown (saturated);
        a crop that is mostly bright and colourless is paper."""
        if name != "cardboard" or crop is None or crop.size == 0:
            return name
        try:
            small = cv2.resize(crop, (48, 48), interpolation=cv2.INTER_AREA)
            hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
            white = ((hsv[..., 1] < 45) & (hsv[..., 2] > 150)).mean()
            brown = ((hsv[..., 0] >= 5) & (hsv[..., 0] <= 25) & (hsv[..., 1] > 70) & (hsv[..., 2] > 60)).mean()
            if white > 0.45 and brown < 0.35:
                return "paper"
        except Exception:
            pass
        return name

    def _classify_crop(self, crop):
        r = self.cls.predict(crop, verbose=False)[0]
        i = int(r.probs.top1)
        return self.fix_paper(r.names[i], crop), float(r.probs.top1conf)

    # ---- region scan: finds waste that the COCO detector has no box for ----
    SCAN = {"image": dict(scales=(0.5, 0.34, 0.25), stride=0.6, cap=80),
            "live": dict(scales=(0.5, 0.34), stride=0.8, cap=20)}
    # COCO classes that are never waste. When the COCO detector is confident about one of these we trust it over the
    # waste classifier (which has never seen buses or people and will confidently mislabel them).
    NOT_WASTE = {"person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck", "boat", "traffic light",
                 "fire hydrant", "stop sign", "parking meter", "bench", "bird", "cat", "dog", "horse", "sheep", "cow",
                 "elephant", "bear", "zebra", "giraffe", "skis", "snowboard", "sports ball", "kite", "baseball bat",
                 "baseball glove", "skateboard", "surfboard", "tennis racket", "chair", "couch", "potted plant", "bed",
                 "dining table", "toilet", "sink", "clock", "teddy bear"}
    TILE_CONF = 0.85       # a window must be this sure to become a detection
    SOLO_CONF = 0.97       # a lone window needs this much confidence...
    MIN_SUPPORT = 2        # ...otherwise this many overlapping same-label windows must agree
    SINGLE_CONF = 0.85     # whole photo this sure -> it is one item, no scan needed

    @staticmethod
    def _iou(a, b):
        ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
        inter = ix * iy
        u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
        return inter / u if u > 0 else 0.0

    def _windows(self, frame, mode, excluded):
        h, w = frame.shape[:2]
        cfg = self.SCAN[mode]; m = min(h, w); wins = []
        for sc in cfg["scales"]:
            side = int(m * sc)
            if side < 48:
                continue
            step = max(16, int(side * cfg["stride"]))
            xs = list(range(0, max(1, w - side + 1), step)); ys = list(range(0, max(1, h - side + 1), step))
            if xs[-1] + side < w: xs.append(w - side)
            if ys[-1] + side < h: ys.append(h - side)
            wins += [(x, y, min(w, x + side), min(h, y + side)) for y in ys for x in xs]
        keep = []
        for (x1, y1, x2, y2) in wins:
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            if any(e[0] <= cx <= e[2] and e[1] <= cy <= e[3] for e in excluded):
                continue  # centre lies on a person / car / etc.
            if cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY).std() < 14:
                continue  # flat background
            keep.append((x1, y1, x2, y2))
        if len(keep) > cfg["cap"]:  # evenly thin out instead of dropping a whole region
            idx = np.linspace(0, len(keep) - 1, cfg["cap"]).astype(int)
            keep = [keep[i] for i in idx]
        return keep

    def _scan(self, frame, mode, excluded, existing):
        wins = self._windows(frame, mode, excluded)
        if not wins:
            return []
        cands = []
        crops = [frame[y1:y2, x1:x2] for (x1, y1, x2, y2) in wins]
        for i in range(0, len(crops), 32):
            for box, crop, r in zip(wins[i:i + 32], crops[i:i + 32], self.cls.predict(crops[i:i + 32], verbose=False)):
                conf = float(r.probs.top1conf)
                nm = self.fix_paper(r.names[int(r.probs.top1)], crop)
                cm = map_label(nm)
                if cm and conf >= self.TILE_CONF:
                    cands.append({"label": nm, "confidence": round(conf, 3), **cm, "box": list(box)})
        cands.sort(key=lambda d: -d["confidence"])
        # support: a real object is seen by several overlapping windows with the same label; a lone window must be very sure
        def support(c):
            return sum(1 for o in cands if o is not c and o["label"] == c["label"] and self._iou(c["box"], o["box"]) > 0.1)
        cands = [c for c in cands if c["confidence"] >= self.SOLO_CONF or support(c) >= self.MIN_SUPPORT]
        kept = []
        for c in cands:  # greedy NMS: same label overlaps >0.25 or any label >0.5 -> duplicate
            dup = any(self._iou(c["box"], k["box"]) > (0.25 if k["label"] == c["label"] else 0.5) for k in kept + existing)
            if not dup:
                kept.append(c)
        return kept

    def detect(self, frame, mode="image", deep=True):
        """mode: 'image' (thorough) or 'live' (fewer windows, keeps the camera loop fast). deep=False -> COCO boxes only."""
        with self.lock:
            self._load()
            res = self.det.predict(frame, conf=self.conf, verbose=False)[0]
            out, excluded = [], []
            h, w = frame.shape[:2]
            for b in res.boxes:
                x1, y1, x2, y2 = [int(v) for v in b.xyxy[0].tolist()]
                name = res.names[int(b.cls[0])]
                conf = float(b.conf[0])
                m = map_label(name)
                if name in self.NOT_WASTE:
                    if conf >= 0.5:
                        excluded.append((x1, y1, x2, y2))  # scan windows centred here are ignored
                    if conf >= 0.8:
                        continue  # sure it is a person / vehicle / animal: do not let the waste classifier relabel it
                if self.cls is not None and not self.custom_det and x2 - x1 > 8 and y2 - y1 > 8:
                    crop = frame[max(0, y1):min(h, y2), max(0, x1):min(w, x2)]
                    if crop.size:
                        cname, cconf = self._classify_crop(crop)
                        cm = map_label(cname)
                        if cm and (cconf > 0.5 or not m):
                            name, conf, m = cname, cconf, cm
                if not m:
                    excluded.append((x1, y1, x2, y2))
                    continue
                out.append({"label": name, "confidence": round(conf, 3), **m, "box": [x1, y1, x2, y2]})
            if self.cls is not None and not self.custom_det:  # a waste-trained detector already finds + names each item
                cname, cconf = self._classify_crop(frame)
                cm = map_label(cname)
                single = bool(cm) and cconf >= self.SINGLE_CONF and len(out) <= 1
                covered = sum((e[2] - e[0]) * (e[3] - e[1]) for e in excluded) / float(max(1, w * h))
                if len(out) <= 1 and cm and covered < 0.3:
                    # 0 or 1 box: the classifier was trained on whole single-item photos, so a confident whole-frame
                    # result beats a COCO-box crop
                    if not out and cconf > 0.6:
                        out.append({"label": cname, "confidence": round(cconf, 3), **cm, "box": [0, 0, w, h]})
                    elif out and cconf >= 0.85 and cname != out[0]["label"] and cconf > out[0]["confidence"]:
                        out[0].update({"label": cname, "confidence": round(cconf, 3), **cm})
                if deep and not single:
                    scan = self._scan(frame, mode, excluded, out)
                    if scan and out and out[0]["box"] == [0, 0, w, h]:
                        out = []  # a whole-frame guess is meaningless once the scene is split into regions
                    out += scan
                out = out[:40]
            for d in out:
                enrich(d, frame, self.unknown_below)
            return out


def draw(frame, dets):
    th_box = max(2, int(round(min(frame.shape[:2]) / 300)))
    fs = max(0.5, min(frame.shape[:2]) / 900)
    for i, d in enumerate(dets, 1):
        r, g, b = COLORS[d["group"]]
        col = (b, g, r)
        x1, y1, x2, y2 = d["box"]
        cv2.rectangle(frame, (x1, y1), (x2, y2), col, th_box)
        txt = f'{i} {d["label"]} {int(d["confidence"]*100)}%'
        (tw, th), _ = cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, fs, 1)
        top = y1 - th - 8 if y1 - th - 8 > 0 else y1
        cv2.rectangle(frame, (x1, top), (x1 + tw + 8, top + th + 8), col, -1)
        cv2.putText(frame, txt, (x1 + 4, top + th + 2), cv2.FONT_HERSHEY_SIMPLEX, fs, (255, 255, 255), 1, cv2.LINE_AA)
    return frame


def summarize(dets):
    s = {"total": len(dets), "groups": {}, "materials": {}}
    for d in dets:
        s["groups"][d["group"]] = s["groups"].get(d["group"], 0) + 1
        s["materials"][d["material"]] = s["materials"].get(d["material"], 0) + 1
    return s
