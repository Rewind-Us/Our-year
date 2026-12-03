"""RapidOCR(onnxruntime)로 같은 PP-OCRv5 모델을 돌린다. server_ocr.py --mode select와 같은 상자 거르기."""
import sys, json, time
import numpy as np
from PIL import Image
from rapidocr import RapidOCR, LangRec, OCRVersion, ModelType
eng = RapidOCR(params={"Global.use_cls": False, "Global.log_level": "error",
    "Det.ocr_version": OCRVersion.PPOCRV5, "Det.model_type": ModelType.MOBILE, "Det.limit_side_len": 960, "Rec.model_type": ModelType.MOBILE, "Rec.lang_type": LangRec.KOREAN, "Rec.ocr_version": OCRVersion.PPOCRV5})
TOP, BOT, MINH, MINS = 0.055, 0.07, 0.6, 0.5
for p in sys.argv[1:]:
    im = np.array(Image.open(p).convert("RGB"))[:, :, ::-1].copy(); h, w = im.shape[:2]
    t = time.perf_counter(); r = eng(im); ms = (time.perf_counter() - t) * 1000
    items = []
    if r.boxes is not None:
        for b, tx, sc in zip(r.boxes, r.txts, r.scores):
            b = np.asarray(b); y0, y1 = b[:, 1].min(), b[:, 1].max(); x0, x1 = b[:, 0].min(), b[:, 0].max()
            items.append((tx, sc, x0, y0, x1, y1))
    med = np.median([i[5] - i[3] for i in items]) if items else 0
    lines = []
    for tx, sc, x0, y0, x1, y1 in items:
        cy = (y0 + y1) / 2 / h
        if h / w > 1.7 and (cy < TOP or cy > 1 - BOT): continue
        if y1 - y0 < MINH * med or sc < MINS or not str(tx).strip(): continue
        lines.append({"t": tx, "x": round(float(x0) / w, 4), "y": round(float(y0) / h, 4), "w": round(float(x1 - x0) / w, 4), "h": round(float(y1 - y0) / h, 4), "c": round(float(sc), 4)})
    lines.sort(key=lambda z: (z["y"], z["x"]))
    print(json.dumps({"file": p.split("/")[-1], "w": w, "h": h, "ms": round(ms, 1), "lines": lines}, ensure_ascii=False), flush=True)
