#!/usr/bin/env python3
"""스크린샷 증강 + 정답 전파.

사용:
    python augment.py --src shots --gold gold.json --out augmented --n 4 --seed 0

- gold.json: {"파일이름": ["키워드1", "키워드2", ...]}
- 장마다 변형 n개를 무작위로 골라 적용하고, 원본 정답을 그대로 이어 붙인
  gold_aug.json을 만든다.
- 변형: 기기 크기 리사이즈(비율 유지 패딩), 업로드 축소, JPEG 재압축,
  상단 6% / 하단 8% 잘라내기, 밝기·대비 ±10%.
- 출력: 원본이름__변형이름.jpg, 변형 이력은 aug_log.jsonl.
"""

import argparse
import json
import os
import random
import sys

from PIL import Image, ImageEnhance, ImageOps

DEVICE_SIZES = [(1080, 2400), (1170, 2532), (1290, 2796)]
UPLOAD_LONG_SIDES = [1280, 960]


def parse_args():
    parser = argparse.ArgumentParser(description="스크린샷 증강 + gold 전파")
    parser.add_argument("--src", required=True, help="원본 스크린샷 폴더")
    parser.add_argument("--gold", required=True, help="gold.json 경로")
    parser.add_argument("--out", required=True, help="출력 폴더")
    parser.add_argument("--n", type=int, default=4, help="장당 변형 개수")
    parser.add_argument("--seed", type=int, default=0, help="난수 시드")
    parser.add_argument(
        "--pad-color",
        default="#ffffff",
        help="리사이즈 패딩 색 (기본 흰색)",
    )
    return parser.parse_args()


def build_specs(rng, n):
    """변형 후보를 만들고 n개를 고른다. n이 후보 수보다 크면 중복 허용."""
    specs = []
    for size in DEVICE_SIZES:
        specs.append(("resize", f"resize_{size[0]}x{size[1]}", {"size": size}))
    for long_side in UPLOAD_LONG_SIDES:
        specs.append(("upload", f"upload_{long_side}", {"long_side": long_side}))
    specs.append(("jpeg", "jpeg", {}))
    specs.append(("crop", "crop_top6", {"edge": "top", "ratio": 0.06}))
    specs.append(("crop", "crop_bottom8", {"edge": "bottom", "ratio": 0.08}))
    specs.append(("tone", "tone", {}))

    if n <= 0:
        return []
    if n <= len(specs):
        return rng.sample(specs, n)

    picked = rng.choices(specs, k=n)
    seen = {}
    unique = []
    for kind, label, params in picked:
        count = seen.get(label, 0)
        seen[label] = count + 1
        unique.append((kind, label if count == 0 else f"{label}_{count + 1}", dict(params)))
    return unique


def apply_variant(image, kind, params, rng, pad_color):
    quality = 92
    info = {}

    if kind == "resize":
        target_w, target_h = params["size"]
        fitted = ImageOps.contain(image, (target_w, target_h), Image.LANCZOS)
        canvas = Image.new("RGB", (target_w, target_h), pad_color)
        canvas.paste(
            fitted,
            ((target_w - fitted.width) // 2, (target_h - fitted.height) // 2),
        )
        image = canvas
        info = {"size": [target_w, target_h], "padding": pad_color}

    elif kind == "upload":
        long_side = params["long_side"]
        copy = image.copy()
        copy.thumbnail((long_side, long_side), Image.LANCZOS)
        image = copy
        info = {"long_side": long_side}

    elif kind == "jpeg":
        quality = rng.randint(55, 75)
        info = {"quality": quality}

    elif kind == "crop":
        w, h = image.size
        if params["edge"] == "top":
            cut = int(round(h * params["ratio"]))
            image = image.crop((0, cut, w, h))
        else:
            cut = int(round(h * params["ratio"]))
            image = image.crop((0, 0, w, h - cut))
        info = {"edge": params["edge"], "ratio": params["ratio"], "cut_px": cut}

    elif kind == "tone":
        brightness = round(rng.uniform(0.9, 1.1), 3)
        contrast = round(rng.uniform(0.9, 1.1), 3)
        image = ImageEnhance.Brightness(image).enhance(brightness)
        image = ImageEnhance.Contrast(image).enhance(contrast)
        info = {"brightness": brightness, "contrast": contrast}

    else:
        raise ValueError(f"알 수 없는 변형: {kind}")

    return image, quality, info


def find_source(src_dir, name):
    direct = os.path.join(src_dir, name)
    if os.path.isfile(direct):
        return direct
    base = os.path.basename(name)
    for root, _, files in os.walk(src_dir):
        if base in files:
            return os.path.join(root, base)
    return None


def extract_keywords(value):
    """["키워드"...] 또는 synth_gold의 {"keywords": [...]} 둘 다 받는다."""
    if isinstance(value, list):
        return [str(k) for k in value]
    if isinstance(value, dict) and isinstance(value.get("keywords"), list):
        return [str(k) for k in value["keywords"]]
    return None


def main():
    args = parse_args()

    if not os.path.isdir(args.src):
        print(f"원본 폴더가 없습니다: {args.src}", file=sys.stderr)
        return 2

    with open(args.gold, encoding="utf-8") as f:
        raw_gold = json.load(f)
    if not isinstance(raw_gold, dict):
        print("gold.json은 {파일이름: [키워드...]} 객체여야 합니다.", file=sys.stderr)
        return 2

    gold = {}
    invalid = []
    for name, value in raw_gold.items():
        keywords = extract_keywords(value)
        if keywords is None:
            invalid.append(name)
            continue
        gold[name] = keywords
    if invalid:
        print(
            f"키워드 형식이 아닌 항목 {len(invalid)}개를 건너뜁니다: {', '.join(invalid[:5])}",
            file=sys.stderr,
        )

    os.makedirs(args.out, exist_ok=True)
    rng = random.Random(args.seed)

    gold_aug = {name: list(keywords) for name, keywords in gold.items()}
    log_path = os.path.join(args.out, "aug_log.jsonl")
    used_names = set(gold_aug)
    processed = 0
    missing = []

    with open(log_path, "w", encoding="utf-8") as log:
        for name in sorted(gold):
            src_path = find_source(args.src, name)
            if src_path is None:
                missing.append(name)
                continue

            with Image.open(src_path) as opened:
                rgba = opened.convert("RGBA")
                original = Image.new("RGB", rgba.size, (255, 255, 255))
                original.paste(rgba, (0, 0), rgba)

            stem = os.path.splitext(os.path.basename(name))[0]
            for kind, label, params in build_specs(rng, args.n):
                image, quality, info = apply_variant(
                    original, kind, params, rng, args.pad_color
                )

                out_name = f"{stem}__{label}.jpg"
                counter = 1
                while out_name in used_names:
                    counter += 1
                    out_name = f"{stem}__{label}_{counter}.jpg"
                used_names.add(out_name)

                out_path = os.path.join(args.out, out_name)
                image.save(out_path, "JPEG", quality=quality, optimize=True)

                gold_aug[out_name] = list(gold[name])
                log.write(
                    json.dumps(
                        {
                            "src": name,
                            "out": out_name,
                            "variant": kind,
                            "label": label,
                            "params": info,
                            "quality": quality,
                            "size": list(image.size),
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                processed += 1

    gold_path = os.path.join(args.out, "gold_aug.json")
    with open(gold_path, "w", encoding="utf-8") as f:
        json.dump(gold_aug, f, ensure_ascii=False, indent=2)

    print(f"원본 {len(gold)}장 중 {len(gold) - len(missing)}장 처리")
    print(f"변형 {processed}개 → {args.out}")
    print(f"정답 {len(gold_aug)}개 → {gold_path}")
    if missing:
        print(f"원본 없음 {len(missing)}장: {', '.join(missing[:5])}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
