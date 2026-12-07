"""사람 마스크(KAN-45). 사진에서 사람이 있는 곳을 흰색으로 칠한 흑백 PNG예요.

잇기 모델 v1은 사람 조각을 뺀 배경끼리만 비교해요(ml/linking/v1/README.md 2단계). 기준값 0.611, 0.631도 이렇게 맞췄어요.
마스크가 없으면 친구 얼굴처럼 두 사진에 다 나온 사람 조각까지 비교해서, 장소가 달라도 점수가 오를 수 있어요.

    앱(KAN-46)  아이폰 Vision 사람 분할 → 흑백 PNG(사람=흰색, 배경=검은색)
    서버        POST /rooms/{id}/photos 의 person_mask(선택)로 받아 확인 → Storage {사진 경로}.mask.png
    분석 워커   사진과 마스크를 같이 받아 linking_v1.preprocess(image, person_mask=...)에 넘겨요(app/linking.py).
                322x322로 줄였을 때 14x14 조각의 절반 넘게 흰색이면 그 조각을 점수에서 빼요.

받을 때 확인하는 것:
- 크기: PERSON_MASK_MAX_BYTES(기본 1MB) 넘으면 413 person_mask_too_large. 4000만 화소 넘는 그림도 같은 오류예요.
- 형식: PNG만 받아요. 못 읽으면 422 invalid_person_mask.
- 비율: 저장한 사진(회전 표시대로 세운 뒤)과 가로세로 비율이 2% 넘게 다르면 422 person_mask_ratio_mismatch.
  예: 사진 1280x960(4:3)에 마스크 960x1280(3:4) → 세로/가로를 바꿔 만든 마스크라 받지 않아요.
  서버가 읽지 못하는 사진(HEIC)은 비율을 알 수 없어 확인하지 않아요. 이런 사진은 모델도 열지 못해 분석에서 빠져요.

저장 모양: 긴 변을 PHOTO_MAX_EDGE(1280)까지 NEAREST로 줄이고, 128 이상을 흰색으로 나눠 1비트 PNG로 저장해요(보통 수 KB).
모델의 preprocess도 같은 기준(127 초과=사람)으로 나누니 결과가 같아요.
"""

import io
import logging

logger = logging.getLogger(__name__)

# 마스크는 흑백이라 작아요. 이보다 크면 압축 폭탄일 수 있어 펼치지 않아요.
MAX_MASK_PIXELS = 40_000_000
# 사진과 마스크 비율 차이 허용(2%). 앱이 마스크를 사진과 조금 다른 크기로 만들어도 받아요(예: 4032x3024 사진에 512x384 마스크).
RATIO_TOLERANCE = 0.02

try:
    from PIL import Image

    PILLOW_ERROR: str | None = None
except ImportError as exc:  # pragma: no cover - Pillow가 없는 환경
    Image = None
    PILLOW_ERROR = str(exc)


class PersonMaskError(ValueError):
    """마스크를 받지 않는 이유. code는 API 오류 코드예요."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def mask_path(photo_path: str) -> str:
    """사진 경로 옆에 둬요. 예: room/user/photo.jpg → room/user/photo.mask.png"""
    stem = photo_path.rsplit(".", 1)[0]
    return f"{stem}.mask.png"


def image_size(data: bytes) -> tuple[int, int] | None:
    """저장한 사진의 (가로, 세로). 읽지 못하면 None(HEIC, Pillow 없음 등)."""
    if Image is None:
        return None
    try:
        with Image.open(io.BytesIO(data)) as image:
            return image.size
    except Exception:
        return None


def prepare_person_mask(data: bytes, photo_size: tuple[int, int] | None, max_edge: int) -> bytes:
    """받은 마스크를 확인하고 저장할 1비트 PNG를 돌려줘요. 받지 않으면 PersonMaskError."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise PersonMaskError("invalid_person_mask", "사람 마스크는 흑백 PNG만 받아요.")
    if Image is None:
        raise PersonMaskError("invalid_person_mask", "지금은 사람 마스크를 읽을 수 없어요.")
    try:
        with Image.open(io.BytesIO(data)) as image:
            width, height = image.size
            if width * height > MAX_MASK_PIXELS:
                raise PersonMaskError("person_mask_too_large", "사람 마스크 그림이 너무 커요.")
            if width < 1 or height < 1:
                raise PersonMaskError("invalid_person_mask", "사람 마스크를 읽지 못했어요.")
            if photo_size is not None and not same_ratio((width, height), photo_size):
                raise PersonMaskError(
                    "person_mask_ratio_mismatch",
                    "사람 마스크와 사진의 가로세로 비율이 달라요. 사진을 세운 방향 그대로 만들어 주세요.",
                )
            gray = image.convert("L")
    except PersonMaskError:
        raise
    except Exception as exc:  # 깨진 PNG, 압축 폭탄 경고 등
        raise PersonMaskError("invalid_person_mask", "사람 마스크를 읽지 못했어요.") from exc

    if max_edge > 0 and max(gray.size) > max_edge:
        gray.thumbnail((max_edge, max_edge), Image.Resampling.NEAREST)
    binary = gray.point(lambda value: 255 if value > 127 else 0).convert("1", dither=Image.Dither.NONE)
    out = io.BytesIO()
    binary.save(out, "PNG", optimize=True)
    return out.getvalue()


def same_ratio(a: tuple[int, int], b: tuple[int, int]) -> bool:
    ratio_a = a[0] / a[1]
    ratio_b = b[0] / b[1]
    return abs(ratio_a - ratio_b) <= RATIO_TOLERANCE * ratio_b


def open_person_mask(data: bytes | None):
    """워커가 받은 마스크 파일 → 흑백 PIL 이미지. 없거나 깨졌으면 None(마스크 없이 분석해요)."""
    if not data or Image is None:
        return None
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
        return image.convert("L")
    except Exception:
        return None
