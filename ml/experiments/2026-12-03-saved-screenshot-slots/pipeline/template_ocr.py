"""앱별 템플릿 OCR (검출 -> 일부만 인식 -> 앱 판별 -> 템플릿 영역만 추가 인식).

인식 시간은 상자 수에 비례하므로, 모든 상자를 읽지 않는다.
1. 검출: 화면의 글자 상자 위치를 모두 찾는다(빠름).
2. 탐색 인식: 글자 높이가 큰 상자 K개만 먼저 읽는다. 제목, 상호, 오버레이 글씨가 대개 여기 든다.
3. 앱 판별: 탐색 결과의 기준 글자로 화면 종류를 정한다.
   - map: "출발"과 "도착" 버튼 -> 버튼 위 카드(상호, 업종, 지역)와 버튼 아래 주소 줄
   - comments: 위쪽 절반의 "댓글" 머리말 -> 머리말 아래 댓글 영역 전체
   - 그 외: 탐색 결과만 쓴다
4. 템플릿 영역에서 아직 안 읽은 상자만 추가로 읽는다.

출력은 server_ocr.py와 같은 JSON 줄 형식에 app, recognized(인식한 상자 수), boxes(검출 상자 수)를 더한다.
"""

import argparse
import json
import sys
import time

import numpy as np
from PIL import Image

UI_WORDS = {"출발", "도착", "예약", "공유", "전화", "문의", "알림받기", "지원하기", "팔로우",
            "댓글올리기...", "홈", "소식", "메뉴", "리뷰", "사진", "주변", "정보"}


def norm(s):
    return "".join(str(s).split())


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("images", nargs="+")
    p.add_argument("--max-side", type=int, default=960)
    p.add_argument("--probe", type=int, default=15, help="먼저 읽을 큰 상자 수")
    p.add_argument("--top", type=float, default=0.055)
    p.add_argument("--bottom", type=float, default=0.07)
    p.add_argument("--min-score", type=float, default=0.5)
    p.add_argument("--no-template", action="store_true", help="탐색 인식만(비교용)")
    return p.parse_args()


def load(path, max_side):
    im = Image.open(path).convert("RGB")
    s = max_side / max(im.size)
    if s < 1:
        im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    return np.array(im)[:, :, ::-1].copy()


def boxes_from(det_res, w, h):
    out = []
    for poly in det_res[0].get("dt_polys", []):
        pts = np.asarray(poly, dtype=np.float32).reshape(-1, 2)
        x0, y0 = pts.min(0)
        x1, y1 = pts.max(0)
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        x1, y1 = min(w, int(np.ceil(x1))), min(h, int(np.ceil(y1)))
        if x1 > x0 and y1 > y0:
            out.append({"x0": x0, "y0": y0, "x1": x1, "y1": y1,
                        "cy": (y0 + y1) / 2 / h, "bh": (y1 - y0) / h})
    return out


def recognize(rec, image, boxes, idx, min_score):
    todo = [i for i in idx if "t" not in boxes[i]]
    if not todo:
        return 0
    crops = [image[boxes[i]["y0"]:boxes[i]["y1"], boxes[i]["x0"]:boxes[i]["x1"]] for i in todo]
    for i, r in zip(todo, rec.predict(crops)):
        t, c = r.get("rec_text", ""), float(r.get("rec_score", 0.0))
        boxes[i]["t"] = t if (str(t).strip() and c >= min_score) else ""
        boxes[i]["c"] = c
    return len(todo)


def find(boxes, words, ylo=0.0, yhi=1.0):
    hits = [b for b in boxes if b.get("t") and ylo <= b["cy"] <= yhi
            and any(norm(b["t"]).startswith(w) for w in words)]
    return hits


def process(path, det, rec, a):
    image = load(path, a.max_side)
    h, w = image.shape[:2]
    t0 = time.perf_counter()
    boxes = boxes_from(det.predict(image), w, h)
    body = [i for i, b in enumerate(boxes) if b["cy"] >= a.top]
    probe = sorted(body, key=lambda i: -boxes[i]["bh"])[: a.probe]
    n = recognize(rec, image, boxes, probe, a.min_score)

    app, keep = "generic", [i for i in probe if a.top <= boxes[i]["cy"] <= 1 - a.bottom]
    if not a.no_template:
        go = find(boxes, ["출발"], 0.15, 0.85)
        arrive = find(boxes, ["도착"], 0.15, 0.85)
        head = find(boxes, ["댓글"], 0.25, 0.55)
        if go and arrive:
            app = "map"
            by = min(b["cy"] for b in go + arrive)
            region = [i for i in body if by - 0.25 <= boxes[i]["cy"] < by - 0.01
                      or by + 0.01 < boxes[i]["cy"] <= by + 0.45 and boxes[i]["bh"] >= 0.012]
            # 지도 위 지명은 카드보다 위에 있으므로 버린다. 버튼 아래는 사진 영역 다음 주소 줄만 의미가 있어
            # 사진 속 작은 글씨를 줄이려고 글자 높이 하한을 둔다.
            n += recognize(rec, image, boxes, region, a.min_score)
            keep = region
        elif head:
            app = "comments"
            hy = min(b["cy"] for b in head)
            region = [i for i in body if hy < boxes[i]["cy"] <= 1 - a.bottom]
            n += recognize(rec, image, boxes, region, a.min_score)
            keep = region
    ms = (time.perf_counter() - t0) * 1000

    lines = []
    for i in sorted(set(keep), key=lambda i: (boxes[i]["y0"], boxes[i]["x0"])):
        b = boxes[i]
        if not b.get("t") or norm(b["t"]) in UI_WORDS:
            continue
        lines.append({"t": b["t"], "x": round(b["x0"] / w, 4), "y": round(b["y0"] / h, 4),
                      "w": round((b["x1"] - b["x0"]) / w, 4), "h": round((b["y1"] - b["y0"]) / h, 4),
                      "c": round(b["c"], 4)})
    return {"file": path.split("/")[-1], "w": w, "h": h, "ms": round(ms, 1), "app": app,
            "boxes": len(boxes), "recognized": n, "lines": lines}


def main():
    a = parse_args()
    from paddleocr import TextDetection, TextRecognition
    det = TextDetection(model_name="PP-OCRv5_mobile_det", device="cpu")
    rec = TextRecognition(model_name="korean_PP-OCRv5_mobile_rec", device="cpu")
    for p in a.images:
        print(json.dumps(process(p, det, rec, a), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    sys.exit(main())
