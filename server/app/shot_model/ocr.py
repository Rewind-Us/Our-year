"""캡처를 긴 변 960px로 맞추고 RapidOCR(PP-OCRv5 mobile, 한국어)로 글자를 읽어요.

글자 상자를 찾은 뒤, 읽기 전에 상태바와 탭바 자리, 아주 작은 글자를 버려요(학습 OCR과 같은 기준).
RapidOCR은 처음 쓸 때 PP-OCRv5 모델 파일을 받아 설치 폴더에 저장해요. LineReader를 만들 때 det, rec 둘 다 미리 불러요.
"""

import io

import numpy as np
from PIL import Image, ImageOps
from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR
from rapidocr.ch_ppocr_rec.typings import TextRecInput
from rapidocr.utils.process_img import get_rotate_crop_image

LONG_EDGE = 960
JPEG_QUALITY = 85
TALL_RATIO = 1.7  # 높이/너비가 이보다 크면 휴대폰 전체 화면으로 봐요.
TOP_BAR, BOTTOM_BAR = 0.055, 0.07
MIN_HEIGHT_RATIO = 0.6
MIN_SCORE = 0.5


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


class LineReader:
    def __init__(self) -> None:
        self._engine = RapidOCR(
            params={
                "Global.use_cls": False,
                "Global.log_level": "error",
                "Det.ocr_version": OCRVersion.PPOCRV5,
                "Det.model_type": ModelType.MOBILE,
                "Det.limit_side_len": LONG_EDGE,
                "Rec.model_type": ModelType.MOBILE,
                "Rec.lang_type": LangRec.KOREAN,
                "Rec.ocr_version": OCRVersion.PPOCRV5,
            }
        )
        # RapidOCR은 글자 상자 찾기(det) 모델을 처음 부를 때에야 받아요. 운영 워커는 패키지 폴더에 쓸 수 없어서(USER worker)
        # 첫 캡처에서 받기가 실패하고 모든 캡처 분석이 실패했어요(12/12). 그래서 여기서 미리 올려,
        # 이미지를 만들 때(Dockerfile.worker의 get_pipeline) det, rec 모델이 모두 받아지게 해요.
        self._engine._load_det_model()
        self._recognize = self._engine._load_rec_model()

    def read(self, image: np.ndarray) -> list[dict]:
        height, width = image.shape[:2]
        found = self._engine(image, use_rec=False, use_cls=False).boxes
        boxes = [np.asarray(box, dtype=np.float32) for box in (found if found is not None else [])]
        if not boxes:
            return []
        median = np.median([np.ptp(box[:, 1]) for box in boxes])

        def keep(box: np.ndarray) -> bool:
            top, bottom = box[:, 1].min(), box[:, 1].max()
            center = (top + bottom) / 2 / height
            if height / width > TALL_RATIO and (center < TOP_BAR or center > 1 - BOTTOM_BAR):
                return False
            return bottom - top >= MIN_HEIGHT_RATIO * median

        boxes = [box for box in boxes if keep(box)]
        if not boxes:
            return []
        read = self._recognize(TextRecInput(img=[get_rotate_crop_image(image, box) for box in boxes]))
        lines = []
        for box, text, score in zip(boxes, read.txts or [], read.scores or []):
            if score < MIN_SCORE or not str(text).strip():
                continue
            x0, y0 = box.min(axis=0)
            x1, y1 = box.max(axis=0)
            lines.append(
                {
                    "t": text,
                    "x": round(float(x0) / width, 4),
                    "y": round(float(y0) / height, 4),
                    "w": round(float(x1 - x0) / width, 4),
                    "h": round(float(y1 - y0) / height, 4),
                    "c": round(float(score), 4),
                }
            )
        return sorted(lines, key=lambda z: (z["y"], z["x"]))
