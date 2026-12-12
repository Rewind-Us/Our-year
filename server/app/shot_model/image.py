"""OCR 전에 캡처를 학습 때와 같은 모양으로 줄여요. rapidocr 없이 불러올 수 있어요(KAN-124).

축소(LANCZOS)와 JPEG 저장 결과는 Pillow 버전에 따라 픽셀이 조금씩 달라지고, 그 차이로 OCR 줄이 바뀌어요.
12/12 확인: Pillow 11.3과 13.0의 결과가 달라 인스타 캡처 130장 중 120장의 줄이 달라졌어요.
학습 데이터는 이 함수와 requirements.txt의 Pillow 버전으로 만들어요. Pillow를 올리면 tests/test_shot_image.py가 실패하니,
그때는 학습 데이터를 새 버전으로 다시 읽고 모델을 다시 학습한 뒤 기대 해시를 바꿔요.
"""

import io

import numpy as np
from PIL import Image, ImageOps

LONG_EDGE = 960
JPEG_QUALITY = 85


def prepare_image(data: bytes) -> np.ndarray:
    """학습 때처럼 긴 변 960px JPEG(품질 85)로 다시 저장한 뒤 BGR 배열로 읽어요."""
    with Image.open(io.BytesIO(data)) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    scale = LONG_EDGE / max(image.size)
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    buffer = io.BytesIO()
    image.resize(size, Image.Resampling.LANCZOS).save(buffer, "JPEG", quality=JPEG_QUALITY)
    with Image.open(buffer) as resized:
        return np.array(resized.convert("RGB"))[:, :, ::-1].copy()
