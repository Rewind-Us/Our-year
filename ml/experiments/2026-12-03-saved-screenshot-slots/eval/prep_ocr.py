"""OCR 전 이미지 전처리 비교. PREP=none|gray|adapt|otsu|clahe|up2|orig
사용: PREP=adapt python prep_ocr.py img1 img2 ... > out.jsonl  (상자 거르기 없이 전체 줄)"""
import sys, os, json, time
import numpy as np, cv2
from PIL import Image
from rapidocr import RapidOCR, LangRec, OCRVersion, ModelType
P = os.environ.get("PREP", "none")
eng = RapidOCR(params={"Global.use_cls": False, "Global.log_level": "error", "Det.ocr_version": OCRVersion.PPOCRV5,
    "Det.model_type": ModelType.MOBILE, "Det.limit_side_len": 960, "Rec.model_type": ModelType.MOBILE,
    "Rec.lang_type": LangRec.KOREAN, "Rec.ocr_version": OCRVersion.PPOCRV5})
def prep(bgr):
    if P in ("none", "orig"): return bgr
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    if P == "gray": out = g
    elif P == "adapt": out = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 10)
    elif P == "otsu": out = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    elif P == "clahe": out = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(g)
    elif P == "up2": return cv2.resize(bgr, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    return cv2.cvtColor(out, cv2.COLOR_GRAY2BGR)
for p in sys.argv[1:]:
    im = prep(np.array(Image.open(p).convert("RGB"))[:, :, ::-1].copy())
    t = time.perf_counter(); r = eng(im); ms = (time.perf_counter() - t) * 1000
    txt = list(r.txts) if r.txts is not None else []
    print(json.dumps({"file": os.path.basename(p), "ms": round(ms, 1), "texts": txt}, ensure_ascii=False), flush=True)
