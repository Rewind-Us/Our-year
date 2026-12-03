"""RapidOCR(onnxruntime) 서버 OCR. 검출 뒤, 읽기 전에 위치와 크기로 상자를 버린다.
- 세로로 긴 화면(높이/너비 > 1.7)의 위 5.5%, 아래 7%(상태바, 탭바)
- 높이가 상자 높이 중앙값의 0.6배 미만인 작은 글자
예전에는 모든 상자를 읽고 나서 같은 기준으로 버렸어요. 읽기 전에 버려도 결과는 같고 장당 약 11% 빨라요.
사용: python rapid_ocr.py img1 img2 ... > ocr.jsonl"""
import sys, json, time
import numpy as np
from PIL import Image
from rapidocr import RapidOCR, LangRec, OCRVersion, ModelType
from rapidocr.utils.process_img import get_rotate_crop_image
from rapidocr.ch_ppocr_rec.typings import TextRecInput

eng = RapidOCR(params={"Global.use_cls": False, "Global.log_level": "error",
    "Det.ocr_version": OCRVersion.PPOCRV5, "Det.model_type": ModelType.MOBILE, "Det.limit_side_len": 960,
    "Rec.model_type": ModelType.MOBILE, "Rec.lang_type": LangRec.KOREAN, "Rec.ocr_version": OCRVersion.PPOCRV5})
rec = eng._load_rec_model()
TOP, BOT, MINH, MINS, TALL = 0.055, 0.07, 0.6, 0.5, 1.7


def ocr(im):
    h, w = im.shape[:2]
    d = eng(im, use_rec=False, use_cls=False)
    boxes = [np.asarray(b, dtype=np.float32) for b in (d.boxes if d.boxes is not None else [])]
    med = np.median([b[:, 1].max() - b[:, 1].min() for b in boxes]) if boxes else 0

    def keep(b):
        y0, y1 = b[:, 1].min(), b[:, 1].max(); cy = (y0 + y1) / 2 / h
        if h / w > TALL and (cy < TOP or cy > 1 - BOT):
            return False
        return y1 - y0 >= MINH * med

    sel = [b for b in boxes if keep(b)]
    r = rec(TextRecInput(img=[get_rotate_crop_image(im, b) for b in sel])) if sel else None
    lines = []
    for b, tx, sc in zip(sel, (r.txts if r else []), (r.scores if r else [])):
        if sc < MINS or not str(tx).strip():
            continue
        x0, y0, x1, y1 = b[:, 0].min(), b[:, 1].min(), b[:, 0].max(), b[:, 1].max()
        lines.append({"t": tx, "x": round(float(x0) / w, 4), "y": round(float(y0) / h, 4),
                      "w": round(float(x1 - x0) / w, 4), "h": round(float(y1 - y0) / h, 4), "c": round(float(sc), 4)})
    lines.sort(key=lambda z: (z["y"], z["x"]))
    return lines, len(boxes), len(sel)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        im = np.array(Image.open(p).convert("RGB"))[:, :, ::-1].copy(); h, w = im.shape[:2]
        t = time.perf_counter(); lines, nb, nr = ocr(im); ms = (time.perf_counter() - t) * 1000
        print(json.dumps({"file": p.split("/")[-1], "w": w, "h": h, "ms": round(ms, 1), "boxes": nb, "read": nr,
                          "lines": lines}, ensure_ascii=False), flush=True)
