"""캡처 모델을 가상 캡처로 처음부터 끝까지 돌려 봐요(KAN-60). 실제 가중치와 한글 글꼴이 필요해요.

    cd server
    SHOT_MODEL_DIR=/srv/models/shots-v1 python -m scripts.check_shot_model
    python -m scripts.check_shot_model --font /usr/share/fonts/truetype/nanum/NanumGothic.ttf --threads 2

읽은 줄, 결과, 불러오기와 장당 시간, 최대 메모리를 출력해요. 글과 이름은 모두 지어낸 것이에요.
"""

import argparse
import io
import statistics
import time

from PIL import Image, ImageDraw, ImageFont

from app.config import get_settings
from app.worker import peak_memory_mb

MAC_FONT = "/System/Library/Fonts/AppleSDGothicNeo.ttc"
# (글자, 크기, 세로 위치). 1170 x 2532 휴대폰 화면 기준이에요.
SCREENS = {
    "빵집": [
        ("별빛가상빵집", 84, 420), ("소금빵이 맛있는 동네 베이커리", 46, 560), ("서울 가상구 별빛로 12", 42, 660),
        ("매일 오전 열시에 문을 열어요", 42, 1200), ("따뜻한 커피와 함께 드셔 보세요", 42, 1270), ("주말에는 일찍 품절돼요", 42, 1700),
    ],
    "전시": [
        ("가상의 빛 사진전", 88, 500), ("별빛미술관 제1전시실", 48, 650), ("12월 한 달 동안 만나는 겨울 풍경", 44, 1150),
        ("온라인 예매 시 할인", 44, 1400), ("관람료 12,000원", 48, 1600),
    ],
    "쇼핑": [
        ("구름 가상 니트 가디건", 64, 1300), ("39,000원", 70, 1430), ("포근한 겨울 신상품", 44, 1560), ("구매하기", 56, 2250),
    ],
    "글자 없음": [],
}


def draw(lines: list[tuple[str, int, int]], font_path: str) -> bytes:
    image = Image.new("RGB", (1170, 2532), "white")
    canvas = ImageDraw.Draw(image)
    for text, size, y in lines:
        canvas.text((90, y), text, fill="black", font=ImageFont.truetype(font_path, size))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description="가상 캡처로 캡처 모델 확인")
    parser.add_argument("--font", default=MAC_FONT, help="한글 글꼴 파일")
    parser.add_argument("--threads", type=int, default=0, help="torch CPU 스레드 수(0이면 기본값)")
    parser.add_argument("--repeat", type=int, default=5, help="시간을 재는 반복 횟수")
    args = parser.parse_args()
    settings = get_settings()
    model_dir = settings.shot_model_dir
    if model_dir is None:
        raise SystemExit("SHOT_MODEL_DIR이 비어 있어요. scripts/download_shot_model.py로 먼저 받아 주세요.")

    import torch

    from app.shot_model.pipeline import get_pipeline

    if args.threads:
        torch.set_num_threads(args.threads)
    started = time.perf_counter()
    pipeline = get_pipeline(model_dir, settings.shot_model_version)
    print(f"모델 {settings.shot_model_version}, 불러오기 {time.perf_counter() - started:.1f}초")

    ocr_ms, model_ms = [], []
    for name, screen in SCREENS.items():
        image = draw(screen, args.font)
        for _ in range(args.repeat):
            start = time.perf_counter()
            lines = pipeline.read_lines(image)
            middle = time.perf_counter()
            found = pipeline.predict_lines(lines)
            if screen:
                ocr_ms.append((middle - start) * 1000)
                model_ms.append((time.perf_counter() - middle) * 1000)
        print(f"\n[{name}] 읽은 줄 {[line['t'] for line in lines]}\n  {found}")
    print(f"\n장당 중앙값: 글자 읽기 {statistics.median(ocr_ms):.0f}ms, 모델 {statistics.median(model_ms):.0f}ms")
    peak = peak_memory_mb()
    print(f"최대 메모리 {peak:.0f}MB" if peak is not None else "최대 메모리 알 수 없음")


if __name__ == "__main__":
    main()
