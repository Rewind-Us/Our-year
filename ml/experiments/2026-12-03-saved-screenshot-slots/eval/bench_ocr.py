"""OCR 처리량 측정: 스레드 수(THREADS), 상하단 미리 자르기(CROP=1)."""
import sys, json, time, os
import numpy as np
from PIL import Image
from rapidocr import RapidOCR, LangRec, OCRVersion, ModelType
TH = int(os.environ.get("THREADS", "-1")); CROP = os.environ.get("CROP") == "1"
eng = RapidOCR(params={"Global.use_cls": False, "Global.log_level": "error",
    "EngineConfig.onnxruntime.intra_op_num_threads": TH,
    "Det.ocr_version": OCRVersion.PPOCRV5, "Det.model_type": ModelType.MOBILE, "Det.limit_side_len": 960,
    "Rec.model_type": ModelType.MOBILE, "Rec.lang_type": LangRec.KOREAN, "Rec.ocr_version": OCRVersion.PPOCRV5})
TOP, BOT, MINH, MINS = 0.055, 0.07, 0.6, 0.5
for p in sys.argv[1:]:
    full = np.array(Image.open(p).convert("RGB"))[:, :, ::-1].copy(); h, w = full.shape[:2]
    off = 0; im = full
    if CROP and h / w > 1.7:  # 상태바와 아래 탭을 인식 전에 잘라낸다
        off = int(h * TOP); im = full[off:h - int(h * BOT)]
    t = time.perf_counter(); r = eng(im); ms = (time.perf_counter() - t) * 1000
    items = []
    if r.boxes is not None:
        for b, tx, sc in zip(r.boxes, r.txts, r.scores):
            b = np.asarray(b); items.append((tx, sc, b[:, 0].min(), b[:, 1].min() + off, b[:, 0].max(), b[:, 1].max() + off))
    med = np.median([i[5] - i[3] for i in items]) if items else 0
    lines = []
    for tx, sc, x0, y0, x1, y1 in items:
        cy = (y0 + y1) / 2 / h
        if h / w > 1.7 and (cy < TOP or cy > 1 - BOT): continue
        if y1 - y0 < MINH * med or sc < MINS or not str(tx).strip(): continue
        lines.append({"t": tx, "x": round(float(x0) / w, 4), "y": round(float(y0) / h, 4), "w": round(float(x1 - x0) / w, 4), "h": round(float(y1 - y0) / h, 4), "c": round(float(sc), 4)})
    lines.sort(key=lambda z: (z["y"], z["x"]))
    print(json.dumps({"file": p.split("/")[-1], "ms": round(ms, 1), "boxes": len(items), "lines": lines}, ensure_ascii=False), flush=True)
