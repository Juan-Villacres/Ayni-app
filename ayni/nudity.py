"""Detector de desnudos (modelo libre de NudeNet, YOLOv8 320 px).

Usa el modelo `320n.onnx` que trae el paquete `nudenet`.  Para ejecutarlo
prefiere onnxruntime; si no está (por ejemplo, Python 3.15 en Windows, que aún
no tiene onnxruntime), usa el motor de redes neuronales de OpenCV, que sí
instala en cualquier versión.  El preprocesado y el posprocesado son los mismos
de NudeNet, así que el resultado es equivalente.

    pip install --no-deps nudenet && pip install opencv-python-headless
"""
from __future__ import annotations

import importlib.util
import os

LABELS = ["FEMALE_GENITALIA_COVERED", "FACE_FEMALE", "BUTTOCKS_EXPOSED", "FEMALE_BREAST_EXPOSED",
          "FEMALE_GENITALIA_EXPOSED", "MALE_BREAST_EXPOSED", "ANUS_EXPOSED", "FEET_EXPOSED", "BELLY_COVERED",
          "FEET_COVERED", "ARMPITS_COVERED", "ARMPITS_EXPOSED", "FACE_MALE", "BELLY_EXPOSED",
          "MALE_GENITALIA_EXPOSED", "ANUS_COVERED", "FEMALE_BREAST_COVERED", "BUTTOCKS_COVERED"]
SIZE = 320


def model_path() -> str | None:
    p = os.environ.get("AYNI_NUDENET_MODEL")
    if p and os.path.exists(p):
        return p
    spec = importlib.util.find_spec("nudenet")      # no importa el paquete (que exige onnxruntime)
    if spec and spec.origin:
        m = os.path.join(os.path.dirname(spec.origin), "320n.onnx")
        if os.path.exists(m):
            return m
    return None


class Detector:
    def __init__(self, path: str, backend: str | None = None):
        import cv2  # noqa: F401
        self.path, self.backend = path, backend
        self._sess = self._net = None
        if backend in (None, "onnxruntime"):
            try:
                import onnxruntime
                self._sess = onnxruntime.InferenceSession(path, providers=["CPUExecutionProvider"])
                self._inp = self._sess.get_inputs()[0].name
                self.backend = "onnxruntime"
            except Exception:
                if backend == "onnxruntime":
                    raise
        if self._sess is None:
            import cv2
            try:
                self._net = cv2.dnn.readNetFromONNX(path)
            except Exception:              # ruta con tildes en Windows: cargar desde memoria
                import numpy as np
                self._net = cv2.dnn.readNetFromONNX(np.fromfile(path, dtype=np.uint8))
            self.backend = "opencv"

    def detect(self, image_path: str) -> list[dict]:
        import cv2
        import numpy as np
        # cv2.imread no abre rutas con tildes en Windows («Aplicación Trueque»):
        # se leen los bytes con numpy y se decodifican en memoria.
        try:
            mat = cv2.imdecode(np.fromfile(image_path, dtype=np.uint8), cv2.IMREAD_COLOR)
        except (OSError, ValueError):
            mat = None
        if mat is None:
            return []
        h0, w0 = mat.shape[:2]
        m = max(h0, w0)
        x_pad, y_pad = m - w0, m - h0
        pad = cv2.copyMakeBorder(mat, 0, y_pad, 0, x_pad, cv2.BORDER_CONSTANT)
        blob = cv2.dnn.blobFromImage(pad, 1 / 255.0, (SIZE, SIZE), (0, 0, 0), swapRB=True, crop=False)
        if self._sess is not None:
            out = self._sess.run(None, {self._inp: blob})[0]
        else:
            self._net.setInput(blob)
            out = self._net.forward()
        rows = np.transpose(np.squeeze(out))
        boxes, scores, ids = [], [], []
        for r in rows:
            cs = r[4:]
            k = int(np.argmax(cs))
            sc = float(cs[k])
            if sc < 0.2:
                continue
            x, y, w, h = r[:4]
            x, y = x - w / 2, y - h / 2
            sx, sy = (w0 + x_pad) / SIZE, (h0 + y_pad) / SIZE
            x, y, w, h = x * sx, y * sy, w * sx, h * sy
            x, y = max(0, min(x, w0)), max(0, min(y, h0))
            boxes.append([float(x), float(y), float(min(w, w0 - x)), float(min(h, h0 - y))])
            scores.append(sc)
            ids.append(k)
        keep = cv2.dnn.NMSBoxes(boxes, scores, 0.25, 0.45) if boxes else []
        return [{"class": LABELS[ids[i]], "score": scores[i], "box": [int(v) for v in boxes[i]]}
                for i in (keep.flatten() if hasattr(keep, "flatten") else keep)]


_DET: Detector | None = None


def detector() -> Detector | None:
    global _DET
    if _DET is None:
        p = model_path()
        if not p:
            return None
        try:
            _DET = Detector(p)
        except Exception:
            return None
    return _DET
