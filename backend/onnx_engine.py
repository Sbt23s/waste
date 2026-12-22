"""Light ONNX runtime replacement for the two ultralytics models (used on serverless hosts where torch does not fit).
Exposes the tiny part of the ultralytics API that detector.py uses:  det.predict(frame, conf=) and cls.predict(img | [imgs])."""
import ast
import cv2
import numpy as np
import onnxruntime as ort


def _session(path):
    so = ort.SessionOptions(); so.intra_op_num_threads = 2
    s = ort.InferenceSession(path, so, providers=["CPUExecutionProvider"])
    names = ast.literal_eval(s.get_modelmeta().custom_metadata_map.get("names", "{}"))
    return s, {int(k): v for k, v in names.items()}


class _T:  # tiny tensor-like so that b.xyxy[0].tolist() / float(b.cls[0]) work
    def __init__(self, v): self.v = v
    def __getitem__(self, i): return self
    def tolist(self): return list(self.v) if hasattr(self.v, "__len__") else self.v
    def __float__(self): return float(self.v)
    def __int__(self): return int(self.v)


class _Box:
    def __init__(self, xyxy, conf, cls): self.xyxy, self.conf, self.cls = _T(xyxy), _T(conf), _T(cls)


class _DetRes:
    def __init__(self, boxes, names): self.boxes, self.names = boxes, names


class OnnxDet:
    def __init__(self, path, size=640):
        self.s, self.names = _session(path); self.size = size; self.inp = self.s.get_inputs()[0].name

    def predict(self, frame, conf=0.25, verbose=False, iou=0.7):
        h, w = frame.shape[:2]
        r = self.size / max(h, w)
        nh, nw = int(round(h * r)), int(round(w * r))
        img = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_LINEAR)
        top, left = (self.size - nh) // 2, (self.size - nw) // 2
        canvas = np.full((self.size, self.size, 3), 114, np.uint8); canvas[top:top + nh, left:left + nw] = img
        x = canvas[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        out = self.s.run(None, {self.inp: np.ascontiguousarray(x)})[0][0].T  # (8400, 4+nc)
        sc = out[:, 4:]; cls = sc.argmax(1); cf = sc.max(1)
        m = cf >= conf; out, cls, cf = out[m], cls[m], cf[m]
        boxes = []
        if len(cf):
            cx, cy, bw, bh = out[:, 0], out[:, 1], out[:, 2], out[:, 3]
            xy = np.stack([cx - bw / 2, cy - bh / 2, bw, bh], 1)
            keep = cv2.dnn.NMSBoxesBatched(xy.tolist(), cf.tolist(), cls.tolist(), conf, iou)
            for i in np.array(keep).reshape(-1):
                x1 = (cx[i] - bw[i] / 2 - left) / r; y1 = (cy[i] - bh[i] / 2 - top) / r
                x2 = (cx[i] + bw[i] / 2 - left) / r; y2 = (cy[i] + bh[i] / 2 - top) / r
                boxes.append(_Box([max(0, x1), max(0, y1), min(w, x2), min(h, y2)], float(cf[i]), int(cls[i])))
        boxes.sort(key=lambda b: -float(b.conf.v))
        return [_DetRes(boxes, self.names)]


class _Probs:
    def __init__(self, p): self.top1, self.top1conf = int(p.argmax()), float(p.max())


class _ClsRes:
    def __init__(self, p, names): self.probs, self.names = _Probs(p), names


class OnnxCls:
    def __init__(self, path, size=224):
        self.s, self.names = _session(path); self.size = size; self.inp = self.s.get_inputs()[0].name

    def _prep(self, img):  # ultralytics classify transform: resize short side -> centre crop, RGB, 0..1
        h, w = img.shape[:2]; s = self.size / min(h, w)
        img = cv2.resize(img, (max(self.size, round(w * s)), max(self.size, round(h * s))), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
        h, w = img.shape[:2]; t, l = (h - self.size) // 2, (w - self.size) // 2
        return img[t:t + self.size, l:l + self.size, ::-1].transpose(2, 0, 1).astype(np.float32) / 255.0

    def predict(self, imgs, verbose=False):
        lst = imgs if isinstance(imgs, (list, tuple)) else [imgs]
        out = []
        for i in lst:  # the exported graph has a fixed batch of 1
            p = self.s.run(None, {self.inp: np.ascontiguousarray(self._prep(i)[None])})[0][0]
            out.append(_ClsRes(p, self.names))
        return out
