"""글자 상자 바깥을 지우고 다시 OCR. MODE=white(흰 배경에 글자 상자만 붙임) | gray(상자 안만 그레이+대비 정규화)"""
import sys, os, json, time
import numpy as np, cv2
from PIL import Image
from rapidocr import RapidOCR, LangRec, OCRVersion, ModelType
M = os.environ.get("MODE", "white"); PAD = 4
eng = RapidOCR(params={"Global.use_cls": False, "Global.log_level": "error", "Det.ocr_version": OCRVersion.PPOCRV5,
    "Det.model_type": ModelType.MOBILE, "Det.limit_side_len": 960, "Rec.model_type": ModelType.MOBILE,
    "Rec.lang_type": LangRec.KOREAN, "Rec.ocr_version": OCRVersion.PPOCRV5})
for p in sys.argv[1:]:
    im = np.array(Image.open(p).convert("RGB"))[:, :, ::-1].copy(); h, w = im.shape[:2]
    t = time.perf_counter(); r1 = eng(im)
    out = np.full_like(im, 255)
    for b in (r1.boxes if r1.boxes is not None else []):
        b = np.asarray(b); x0, y0 = np.maximum(b.min(0).astype(int) - PAD, 0); x1, y1 = b.max(0).astype(int) + PAD
        crop = im[y0:y1, x0:x1]
        if M == "gray":
            g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY); g = cv2.normalize(g, None, 0, 255, cv2.NORM_MINMAX)
            crop = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
        out[y0:y1, x0:x1] = crop
    r2 = eng(out); ms = (time.perf_counter() - t) * 1000
    print(json.dumps({"file": os.path.basename(p), "ms": round(ms, 1), "texts": list(r2.txts) if r2.txts is not None else [],
                      "n1": len(r1.txts or []), "n2": len(r2.txts or [])}, ensure_ascii=False), flush=True)
