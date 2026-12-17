"""Run the Year Book photo selector against a gallery folder."""

import argparse
import json
from pathlib import Path
import sys

from .album import recommend_album
from .nima import MODEL_DIR, REPOSITORY, REVISION, Nima


def main() -> None:
    parser = argparse.ArgumentParser(description="잇기로 확정한 사진을 유지하고 이어북의 빈 달에 사진을 골라요.")
    parser.add_argument("folder", type=Path, help="사진이 있는 폴더")
    parser.add_argument("--year", required=True, type=int, help="이어북을 만들 연도")
    parser.add_argument("--input", type=Path, help="confirmed_months와 photos를 담은 선택 입력 JSON")
    parser.add_argument("--model-dir", type=Path, default=MODEL_DIR)
    parser.add_argument("--technical-min", type=float, default=4.0)
    parser.add_argument("--window-seconds", type=int, default=60)
    parser.add_argument("--hash-distance", type=int, default=10)
    parser.add_argument("--output", type=Path, help="새 결과 JSON 파일. 지정하지 않으면 표준 출력으로 보내요.")
    args = parser.parse_args()
    if args.output and args.output.suffix.lower() != ".json":
        parser.error("--output에는 새 .json 파일을 지정해 주세요.")

    try:
        request = json.loads(args.input.read_text(encoding="utf-8-sig")) if args.input else {}
        if not isinstance(request, dict):
            raise ValueError("입력 JSON은 객체여야 해요.")
        result = recommend_album(
            args.folder, Nima(args.model_dir).score, year=args.year,
            confirmed=request.get("confirmed_months"), entries=request.get("photos"),
            technical_min=args.technical_min, window_seconds=args.window_seconds, hash_distance=args.hash_distance,
        )
        result["model"] = {"repository": REPOSITORY, "revision": REVISION}
        payload = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
        if args.output:
            with args.output.open("x", encoding="utf-8") as destination:
                destination.write(payload)
        else:
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stdout.write(payload)
    except (ImportError, OSError, ValueError) as exc:
        parser.exit(1, f"이어북 사진 추천 실패: {exc}\n")


if __name__ == "__main__":
    main()
