"""사진을 저장하기 전에 긴 변을 줄여요(설정 PHOTO_MAX_EDGE, 기본 1280px).

잇기 모델(ml/linking/v1)은 긴 변 1280px로 줄인 사진을 입력으로 써요. 더 큰 사진을 저장해도 분석에 쓰이지 않고
Storage 용량(Supabase 무료 플랜 1GB)과 미리보기 전송량만 늘어서, 받자마자 줄여요(KAN-42).

    4032×3024 JPEG(약 3MB) → 1280×960 JPEG(약 0.2~0.4MB)
    1000×800 사진             → 그대로(이미 작아요)

- 사진 방향: 휴대폰 사진은 EXIF의 "회전" 표시로 세로 사진을 나타내기도 해요. EXIF를 지우면 이 표시도 사라져서,
  줄일 때 표시대로 픽셀을 돌려 저장해요. 그래서 작은 사진이라도 회전 표시가 있으면 다시 저장해요.
- 다시 저장한 파일에는 EXIF를 넣지 않아요. 그 뒤에 image_meta.strip_metadata도 한 번 더 거쳐요.
- JPEG, PNG, WebP만 줄여요. HEIC는 Pillow가 읽지 못해서 그대로 저장해요(앱이 JPEG로 바꿔 보내는 걸 권해요).
- 읽지 못하는 파일, 너무 큰 그림(1억 화소 넘음)은 줄이지 않고 그대로 돌려줘요. 파일 크기는 PHOTO_MAX_BYTES로 이미 막혀요.
- Pillow를 불러오지 못하면(설치 안 됨, Windows 스마트 앱 컨트롤 차단 등) 줄이지 않고 경고만 남겨요. 서버는 그대로 돌아요.
"""

import io
import logging

logger = logging.getLogger(__name__)

# 이보다 큰 그림은 펼치는 데 메모리가 너무 많이 들어서 줄이지 않아요. 휴대폰 사진은 커도 4800만 화소 정도예요.
MAX_PIXELS = 100_000_000
JPEG_QUALITY = 85
WEBP_QUALITY = 85
_FORMATS = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}
_ORIENTATION_TAG = 0x0112

try:
    from PIL import Image, ImageOps

    PILLOW_ERROR: str | None = None
except ImportError as exc:  # pragma: no cover - Pillow가 없는 환경
    Image = ImageOps = None
    PILLOW_ERROR = str(exc)


def shrink_image(data: bytes, content_type: str, max_edge: int) -> bytes:
    """긴 변이 max_edge보다 크거나 회전 표시가 있으면 줄이고 돌려 다시 저장한 파일을, 아니면 data를 그대로 돌려줘요."""
    fmt = _FORMATS.get(content_type)
    if max_edge <= 0 or fmt is None:
        return data
    if Image is None:
        logger.warning("Pillow를 불러오지 못해 사진을 줄이지 않고 저장해요: %s", PILLOW_ERROR)
        return data
    try:
        with Image.open(io.BytesIO(data)) as image:
            width, height = image.size
            if width * height > MAX_PIXELS:
                return data
            orientation = image.getexif().get(_ORIENTATION_TAG, 1)
            if max(width, height) <= max_edge and orientation in (1, None):
                return data
            if fmt == "JPEG":
                # JPEG는 필요한 크기 가까이로 줄여 읽어서 빨라요(정확한 크기는 아래 thumbnail이 맞춰요).
                image.draft(image.mode, (max_edge, max_edge))
            icc_profile = image.info.get("icc_profile")
            resized = ImageOps.exif_transpose(image)
            resized.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
            return _encode(resized, fmt, icc_profile)
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        logger.info("사진을 줄이지 못해 그대로 저장해요: %s", exc)
        return data


def _encode(image, fmt: str, icc_profile: bytes | None) -> bytes:
    options: dict = {}
    if icc_profile:
        options["icc_profile"] = icc_profile  # 색 정보는 남겨요(EXIF가 아니에요).
    if fmt == "JPEG":
        if image.mode not in ("RGB", "L", "CMYK"):
            image = image.convert("RGB")
        options.update(quality=JPEG_QUALITY, optimize=True)
    elif fmt == "WEBP":
        options.update(quality=WEBP_QUALITY)
    else:
        options.update(optimize=True)
    out = io.BytesIO()
    image.save(out, fmt, **options)
    return out.getvalue()


def compact_jpeg(data: bytes, max_edge: int, quality: int) -> bytes | None:
    """긴 변을 max_edge 이하로 줄인 JPEG를 돌려줘요. 더 작아지지 않거나 읽지 못하면 None이에요.

    분석이 끝난 캡처를 보관용으로 줄일 때 써요(KAN-134). 투명한 PNG는 흰 배경에 얹어요.
    """
    if Image is None or max_edge <= 0:
        return None
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.size[0] * image.size[1] > MAX_PIXELS:
                return None
            image = ImageOps.exif_transpose(image)
            if image.mode in ("RGBA", "LA", "P"):
                image = image.convert("RGBA")
                background = Image.new("RGB", image.size, (255, 255, 255))
                background.paste(image, mask=image.getchannel("A"))
                image = background
            elif image.mode != "RGB":
                image = image.convert("RGB")
            image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            image.save(out, "JPEG", quality=quality, optimize=True)
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        logger.info("캡처를 줄이지 못해 원본을 그대로 둬요: %s", exc)
        return None
    compact = out.getvalue()
    return compact if len(compact) < len(data) else None
