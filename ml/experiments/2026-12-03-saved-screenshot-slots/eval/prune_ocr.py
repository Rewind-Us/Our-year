"""검출 뒤, 읽기(인식) 전에 위치와 크기만으로 상자를 버린다. rapid_ocr.py와 같은 출력 형식.
PRUNE=0: 전부 읽고 나서 거르기(지금 방식)
PRUNE=1: 같은 거르기(위아래 띠, 작은 글자)를 읽기 전에
PRUNE=2: 1 + 더 작은 글자(중간값 0.8배 미만)와 아주 좁은 상자(너비 2.5% 미만) 버리기"""
import sys, os, json, time
import numpy as np
from PIL import Image
from rapidocr import RapidOCR, LangRec, OCRVersion, ModelType
from rapidocr.utils.process_img import get_rotate_crop_image
from rapidocr.ch_ppocr_rec.typings import TextRecInput
MODE = os.environ.get("PRUNE", "0")
eng = RapidOCR(params={"Global.use_cls": False, "Global.log_level": "error", "Det.ocr_version": OCRVersion.PPOCRV5,
    "Det.model_type": ModelType.MOBILE, "Det.limit_side_len": 960, "Rec.model_type": ModelType.MOBILE,
    "Rec.lang_type": LangRec.KOREAN, "Rec.ocr_version": OCRVersion.PPOCRV5})
rec = eng._load_rec_model()
TOP, BOT, MINS = 0.055, 0.07, 0.5
MINH = 0.8 if MODE == "2" else 0.6
for p in sys.argv[1:]:
    im = np.array(Image.open(p).convert("RGB"))[:, :, ::-1].copy(); h, w = im.shape[:2]
    t0 = time.perf_counter(); d = eng(im, use_rec=False, use_cls=False); t1 = time.perf_counter()
    boxes = [np.asarray(b, dtype=np.float32) for b in (d.boxes if d.boxes is not None else [])]
    hs = [b[:, 1].max() - b[:, 1].min() for b in boxes]; med = np.median(hs) if hs else 0
    def geo_ok(b):
        y0, y1 = b[:, 1].min(), b[:, 1].max(); cy = (y0 + y1) / 2 / h
        if h / w > 1.7 and (cy < TOP or cy > 1 - BOT): return False
        if y1 - y0 < MINH * med: return False
        if MODE == "2" and (b[:, 0].max() - b[:, 0].min()) < 0.025 * w: return False
        return True
    sel = boxes if MODE == "0" else [b for b in boxes if geo_ok(b)]
    crops = [get_rotate_crop_image(im, b) for b in sel]
    r = rec(TextRecInput(img=crops)) if crops else None; t2 = time.perf_counter()
    lines = []
    for b, tx, sc in zip(sel, (r.txts if r else []), (r.scores if r else [])):
        if MODE == "0" and not geo_ok(b): continue
        if sc < MINS or not str(tx).strip(): continue
        x0, y0, x1, y1 = b[:, 0].min(), b[:, 1].min(), b[:, 0].max(), b[:, 1].max()
        lines.append({"t": tx, "x": round(float(x0) / w, 4), "y": round(float(y0) / h, 4), "w": round(float(x1 - x0) / w, 4), "h": round(float(y1 - y0) / h, 4), "c": round(float(sc), 4)})
    lines.sort(key=lambda z: (z["y"], z["x"]))
    print(json.dumps({"file": os.path.basename(p), "w": w, "h": h, "ms": round((t2 - t0) * 1000, 1), "det_ms": round((t1 - t0) * 1000, 1),
                      "boxes": len(boxes), "read": len(sel), "lines": lines}, ensure_ascii=False), flush=True)
