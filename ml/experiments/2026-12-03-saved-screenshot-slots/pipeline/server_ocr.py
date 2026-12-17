#!/usr/bin/env python3
"""PaddleOCR 기반 서버 OCR (한국어, CPU).

사용:
    python server_ocr.py --mode full 이미지1.png 이미지2.png > out.jsonl
    python server_ocr.py --mode select 이미지1.png 이미지2.png > out_select.jsonl

출력(한 장당 JSON 한 줄):
    {"file": 이름, "w": 너비, "h": 높이, "ms": 처리시간,
     "lines": [{"t": 글자, "x": 0~1, "y": 0~1, "w": 0~1, "h": 0~1, "c": 신뢰도}]}

select 모드는 먼저 글자 상자만 검출한 뒤
 - 세로로 긴 화면의 위 5.5% / 아래 7% 안에 중심이 있는 상자
 - 상자 높이가 그 장 상자 높이 중앙값의 0.6배 미만인 상자
를 버리고, 남은 상자만 잘라 인식한다. 인식 신뢰도 0.5 미만도 버린다.
"""

import argparse
import json
import os
import sys
import time

import cv2
import numpy as np


def parse_args():
    parser = argparse.ArgumentParser(description="PaddleOCR 서버 OCR (한국어, CPU)")
    parser.add_argument(
        "--mode",
        required=True,
        choices=["full", "select"],
        help="full: 화면 전체 인식, select: 검출→상자 필터→인식",
    )
    parser.add_argument("images", nargs="+", help="이미지 파일들")
    parser.add_argument("--max-width", type=int, default=1080, help="긴 이미지 최대 너비")
    parser.add_argument("--device", default="cpu", help="cpu, gpu:0 등")
    parser.add_argument("--lang", default="korean", help="PaddleOCR 언어")
    parser.add_argument("--det-model", default="PP-OCRv5_server_det")
    parser.add_argument("--rec-model", default="korean_PP-OCRv5_mobile_rec")
    parser.add_argument(
        "--tall-ratio", type=float, default=1.7, help="세로로 긴 화면 판정 높이/너비"
    )
    parser.add_argument("--top-crop", type=float, default=0.055, help="위쪽 버릴 비율")
    parser.add_argument("--bottom-crop", type=float, default=0.07, help="아래쪽 버릴 비율")
    parser.add_argument(
        "--min-height-ratio",
        type=float,
        default=0.6,
        help="상자 높이 중앙값 대비 최소 비율",
    )
    parser.add_argument("--min-score", type=float, default=0.5, help="최소 인식 신뢰도")
    return parser.parse_args()


def load_image(path):
    data = np.fromfile(path, dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"이미지를 읽을 수 없습니다: {path}")
    return image


def resize_for_ocr(image, max_width):
    h, w = image.shape[:2]
    if max_width and w > max_width:
        scale = max_width / float(w)
        image = cv2.resize(
            image, (max_width, max(1, int(round(h * scale)))), interpolation=cv2.INTER_AREA
        )
    return image


def poly_to_box(poly, width, height):
    pts = np.asarray(poly, dtype=np.float32).reshape(-1, 2)
    x0, y0 = pts[:, 0].min(), pts[:, 1].min()
    x1, y1 = pts[:, 0].max(), pts[:, 1].max()
    return {
        "x": round(float(x0) / width, 4),
        "y": round(float(y0) / height, 4),
        "w": round(float(x1 - x0) / width, 4),
        "h": round(float(y1 - y0) / height, 4),
    }


def make_line(text, poly, score, width, height):
    box = poly_to_box(poly, width, height)
    return {
        "t": str(text),
        "x": box["x"],
        "y": box["y"],
        "w": box["w"],
        "h": box["h"],
        "c": round(float(score), 4),
    }


def sort_lines(lines):
    # 같은 줄에서 검출된 조각들은 y가 미세하게 달라도 x 순서로 읽는다.
    return sorted(lines, key=lambda line: (round(line["y"] * 40), line["x"]))


def build_engines(args):
    if args.mode == "full":
        from paddleocr import PaddleOCR

        return {
            "ocr": PaddleOCR(
                lang=args.lang,
                ocr_version="PP-OCRv5",
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
                device=args.device,
            )
        }

    from paddleocr import TextDetection, TextRecognition

    return {
        "det": TextDetection(model_name=args.det_model, device=args.device),
        "rec": TextRecognition(model_name=args.rec_model, device=args.device),
    }


def run_full(engines, image, args):
    h, w = image.shape[:2]
    results = engines["ocr"].predict(image)
    if not results:
        return []
    result = results[0]
    polys = result.get("rec_polys")
    texts = result.get("rec_texts")
    scores = result.get("rec_scores")
    polys = [] if polys is None else list(polys)
    texts = [] if texts is None else list(texts)
    scores = [] if scores is None else list(scores)
    lines = [
        make_line(text, poly, score, w, h)
        for text, poly, score in zip(texts, polys, scores)
        if str(text).strip()
    ]
    return sort_lines(lines)


def run_select(engines, image, args):
    h, w = image.shape[:2]
    tall = h / float(w) > args.tall_ratio

    det_results = engines["det"].predict(image)
    polys = []
    if det_results:
        raw = det_results[0].get("dt_polys")
        if raw is not None:
            polys = list(raw)
    if len(polys) == 0:
        return []

    heights = []
    for poly in polys:
        pts = np.asarray(poly, dtype=np.float32).reshape(-1, 2)
        heights.append(float(pts[:, 1].max() - pts[:, 1].min()))
    median_height = float(np.median(heights)) if heights else 0.0

    kept = []
    for poly in polys:
        pts = np.asarray(poly, dtype=np.float32).reshape(-1, 2)
        box_h = float(pts[:, 1].max() - pts[:, 1].min())
        center_y = float(pts[:, 1].mean()) / float(h)

        if tall and (
            center_y < args.top_crop or center_y > 1.0 - args.bottom_crop
        ):
            continue
        if median_height > 0 and box_h < args.min_height_ratio * median_height:
            continue

        x0 = max(0, int(np.floor(pts[:, 0].min())))
        y0 = max(0, int(np.floor(pts[:, 1].min())))
        x1 = min(w, int(np.ceil(pts[:, 0].max())))
        y1 = min(h, int(np.ceil(pts[:, 1].max())))
        if x1 <= x0 or y1 <= y0:
            continue
        kept.append((poly, image[y0:y1, x0:x1]))

    if not kept:
        return []

    rec_results = engines["rec"].predict([crop for _, crop in kept])
    if len(rec_results) != len(kept):
        raise RuntimeError(
            f"인식 결과 수가 상자 수와 다릅니다: {len(rec_results)} != {len(kept)}"
        )
    lines = []
    for (poly, _), rec in zip(kept, rec_results):
        text = rec.get("rec_text")
        score = rec.get("rec_score")
        if isinstance(text, (list, tuple)):
            text = text[0] if text else ""
        if isinstance(score, (list, tuple)):
            score = score[0] if score else 0.0
        if not str(text).strip():
            continue
        if float(score) < args.min_score:
            continue
        lines.append(make_line(text, poly, score, w, h))

    return sort_lines(lines)


def process(path, engines, args):
    original = load_image(path)
    orig_h, orig_w = original.shape[:2]

    image = resize_for_ocr(original, args.max_width)
    h, w = image.shape[:2]

    started = time.perf_counter()
    if args.mode == "full":
        lines = run_full(engines, image, args)
    else:
        lines = run_select(engines, image, args)
    elapsed_ms = (time.perf_counter() - started) * 1000.0

    return {
        "file": os.path.basename(path),
        "w": int(orig_w),
        "h": int(orig_h),
        "ms": round(elapsed_ms, 1),
        "lines": lines,
    }


def main():
    args = parse_args()

    missing = [path for path in args.images if not os.path.isfile(path)]
    if missing:
        for path in missing:
            print(f"파일 없음: {path}", file=sys.stderr)
        return 2

    engines = build_engines(args)

    for path in args.images:
        result = process(path, engines, args)
        print(json.dumps(result, ensure_ascii=False), flush=True)

    return 0


if __name__ == "__main__":
    sys.exit(main())
