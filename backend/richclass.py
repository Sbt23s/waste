"""Phase 6: rich classification. Cheap, explainable heuristics applied on top of the YOLO label + crop.
They are NOT a trained model: condition / contamination / quality are image-statistics estimates and
should be treated as indicative. Replace with trained heads later without changing the API fields."""
import cv2
import numpy as np
import categories

PLASTIC = [(("bottle", "water", "soda", "pet"), "PET (#1)"), (("jug", "detergent", "milk", "shampoo"), "HDPE (#2)"),
           (("bag", "wrapper", "film", "packet"), "LDPE (#4) film"), (("cup", "lid", "straw", "toothbrush", "container"), "PP/PS (#5/#6)")]
PAPER = [(("cardboard", "carton", "box"), "corrugated cardboard"), (("newspaper",), "newsprint"), (("book", "magazine"), "book/magazine"),
         (("paper",), "office paper")]


def _pick(table, label, default):
    l = label.lower()
    for keys, val in table:
        if any(k in l for k in keys):
            return val
    return default


def enrich(d, frame, unknown_below=0.35):
    x1, y1, x2, y2 = d["box"]
    h, w = frame.shape[:2]
    area = max(0, (x2 - x1) * (y2 - y1)) / float(max(1, w * h))
    d["size"] = "small" if area < 0.04 else "medium" if area < 0.2 else "large"
    d["size_pct"] = round(area * 100, 1)
    rec, haz = categories.flags(d["material"])
    d["hazardous"] = haz
    d["plastic_type"] = _pick(PLASTIC, d["label"], "unspecified") if d["material"] == "plastic" else None
    d["paper_type"] = _pick(PAPER, d["label"], "mixed paper") if d["material"] == "paper" else None
    crop = frame[max(0, y1):min(h, y2), max(0, x1):min(w, x2)]
    sharp, dirty = 0.5, 0.0
    if crop.size and crop.shape[0] > 4 and crop.shape[1] > 4:
        small = cv2.resize(crop, (64, 64))
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        sharp = float(min(1.0, cv2.Laplacian(gray, cv2.CV_64F).var() / 500.0))
        # 'dirty' = share of dark, desaturated, brownish pixels (stains / grime) in the crop
        hh, ss, vv = hsv[..., 0], hsv[..., 1], hsv[..., 2]
        grime = (vv < 90) | ((ss < 60) & (vv < 130)) | ((hh > 8) & (hh < 22) & (ss > 60) & (vv < 140))
        dirty = float(np.mean(grime))
    d["contamination"] = "high" if dirty > 0.55 else "medium" if dirty > 0.3 else "low" if dirty > 0.12 else "none"
    d["condition"] = "damaged/dirty" if dirty > 0.55 else "used" if dirty > 0.25 else "good"
    d["recyclable"] = bool(rec and d["contamination"] != "high")
    d["quality"] = round(100 * (0.55 * d["confidence"] + 0.25 * sharp + 0.2 * (1 - min(1.0, dirty * 1.5))), 1)
    d["unknown"] = bool(d["confidence"] < unknown_below)
    if d["unknown"]:
        d["tip"] = "Low confidence - please check manually. " + d.get("tip", "")
    return d
