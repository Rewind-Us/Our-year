"""OCR 전 축소 결과 고정(KAN-124). 개인 데이터 없이 만든 가상 화면 두 장의 결과 해시를 확인해요.

Pillow(축소, JPEG 저장)나 numpy 버전이 바뀌면 픽셀이 달라지고 OCR 줄과 모델 정확도가 조용히 바뀌어요.
이 테스트가 실패하면 버전을 되돌리거나, 학습 데이터를 새 버전으로 다시 읽고 모델을 다시 학습한 뒤 해시를 바꿔요.
"""

import io
from hashlib import sha256

import numpy as np
from PIL import Image

from app.shot_model.image import prepare_image


def screen(width: int, height: int, seed: int) -> bytes:
    """줄무늬, 글자 크기 상자, 그러데이션이 섞인 가상 휴대폰 화면(PNG)."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:height, 0:width]
    base = (np.sin(x / 7.0) * 60 + np.cos(y / 11.0) * 60 + 128).astype(np.uint8)
    image = np.stack([base, base[::-1], np.roll(base, 37, axis=1)], axis=-1)
    for _ in range(40):  # 글자 줄처럼 보이는 어두운 상자
        top, left = rng.integers(0, height - 40), rng.integers(0, width - 300)
        image[top : top + rng.integers(12, 40), left : left + rng.integers(60, 300)] = rng.integers(0, 60)
    buffer = io.BytesIO()
    Image.fromarray(image).save(buffer, "PNG")
    return buffer.getvalue()


EXPECTED = {
    (1170, 2532, 1): "4e41129d17575e35e741835d9b378172b7da6616b2635c6886b3c5cb13a4a240",
    (828, 1792, 2): "f646cb9c525c4782d0433923070e3d030f8cb3ca7dd5d07ea0ef02732af87217",
}


def test_prepare_image_output_is_pinned():
    for (width, height, seed), digest in EXPECTED.items():
        array = prepare_image(screen(width, height, seed))
        assert max(array.shape[:2]) == 960
        assert sha256(array.tobytes()).hexdigest() == digest, (width, height, seed)
