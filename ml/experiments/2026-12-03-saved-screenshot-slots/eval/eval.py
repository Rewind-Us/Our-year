#!/usr/bin/env python3
"""OCR 결과 평가: gold 키워드 대비 재현율과 잡음 비율.

사용:
    python eval.py --gold gold.json ocr1.jsonl ocr2.jsonl ...
    python eval.py --gold gold.json --json detail.json ocr_full.jsonl ocr_select.jsonl

gold.json 형식:
    {"파일이름": ["키워드1", "키워드2", ...], ...}

지표:
    재현율   = 키워드 중 OCR 전체 글자에 포함된 비율
    잡음 비율 = 어떤 키워드와도 겹치지 않는 줄의 비율
    ms       = 장당 처리 시간(OCR JSONL의 ms 평균)
"""

import argparse
import json
import os
import sys


def norm(text):
    return "".join(text.split()).lower()


def shares_trigram(a, b):
    if len(a) < 3 or len(b) < 3:
        return False
    grams = {a[i : i + 3] for i in range(len(a) - 2)}
    return any(b[i : i + 3] in grams for i in range(len(b) - 2))


def overlaps(line_norm, keywords_norm):
    """줄과 키워드가 서로 포함되거나 3자 이상 공통 부분 문자열이 있으면 겹침."""
    if not line_norm:
        return False
    for kw in keywords_norm:
        if not kw:
            continue
        if line_norm in kw or kw in line_norm:
            return True
        if shares_trigram(line_norm, kw):
            return True
    return False


def load_gold(path):
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    if not isinstance(raw, dict):
        raise SystemExit("gold.json은 {파일이름: [키워드...]} 객체여야 합니다.")
    return {name: [str(k) for k in kws] for name, kws in raw.items()}


def load_ocr(path):
    entries = {}
    with open(path, encoding="utf-8") as f:
        for lineno, raw in enumerate(f, 1):
            raw = raw.strip()
            if not raw:
                continue
            try:
                item = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise SystemExit(f"{path}:{lineno} JSON 오류: {exc}")
            name = item.get("file")
            if not name:
                raise SystemExit(f"{path}:{lineno} file 필드가 없습니다.")
            entries[name] = item
    return entries


def evaluate_image(entry, keywords):
    lines = entry.get("lines") or []
    texts = [str(line.get("t", "")) for line in lines]
    full = norm(" ".join(texts))
    kws = [norm(k) for k in keywords]
    kws = [k for k in kws if k]

    if kws:
        hit = sum(1 for kw in kws if kw in full)
        recall = hit / len(kws)
    else:
        recall = 0.0

    if texts:
        noisy = sum(
            1 for text in texts if not overlaps(norm(text), kws)
        )
        noise = noisy / len(texts)
    else:
        noise = 0.0

    return {
        "file": entry.get("file"),
        "keywords": len(kws),
        "recall": round(recall, 4),
        "noise": round(noise, 4),
        "lines": len(texts),
        "ms": round(float(entry.get("ms") or 0), 1),
    }


def summarize(rows):
    n = len(rows)
    if not n:
        return {"images": 0, "recall": 0.0, "noise": 0.0, "lines": 0, "ms": 0.0}
    return {
        "images": n,
        "recall": round(sum(r["recall"] for r in rows) / n, 4),
        "noise": round(sum(r["noise"] for r in rows) / n, 4),
        "lines": sum(r["lines"] for r in rows),
        "ms": round(sum(r["ms"] for r in rows) / n, 1),
    }


def print_table(results):
    headers = ["file", "imgs", "recall", "noise", "lines", "ms"]
    rows = []
    for name, summary in results.items():
        rows.append(
            [
                name,
                str(summary["images"]),
                f"{summary['recall'] * 100:.1f}%",
                f"{summary['noise'] * 100:.1f}%",
                str(summary["lines"]),
                f"{summary['ms']:.0f}",
            ]
        )

    widths = [
        max(len(headers[i]), *(len(row[i]) for row in rows)) if rows else len(headers[i])
        for i in range(len(headers))
    ]
    print("  ".join(h.ljust(widths[i]) for i, h in enumerate(headers)))
    print("  ".join("-" * widths[i] for i in range(len(headers))))
    for row in rows:
        print("  ".join(row[i].ljust(widths[i]) for i in range(len(headers))))


def main():
    parser = argparse.ArgumentParser(description="OCR 키워드 재현율/잡음 비율 평가")
    parser.add_argument("--gold", required=True, help="gold.json 경로")
    parser.add_argument("--json", help="장별 결과를 저장할 JSON 경로")
    parser.add_argument("ocr", nargs="+", help="OCR JSONL 파일들")
    args = parser.parse_args()

    gold = load_gold(args.gold)
    print(f"gold: {len(gold)}장, 키워드 {sum(len(v) for v in gold.values())}개")

    results = {}
    detail = {}
    for path in args.ocr:
        entries = load_ocr(path)
        rows = []
        missing = []
        for name, kws in gold.items():
            if name not in entries:
                missing.append(name)
                continue
            rows.append(evaluate_image(entries[name], kws))
        extra = [name for name in entries if name not in gold]

        key = os.path.basename(path)
        results[key] = summarize(rows)
        detail[key] = rows

        notes = []
        if missing:
            notes.append(f"누락 {len(missing)}장")
        if extra:
            notes.append(f"gold에 없는 장 {len(extra)}장")
        if notes:
            print(f"  ! {key}: {', '.join(notes)}")

    if not results:
        raise SystemExit("평가할 결과가 없습니다.")

    print()
    print_table(results)

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(detail, f, ensure_ascii=False, indent=2)
        print(f"\n장별 결과 저장: {args.json}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
