"""사진 파일의 숨은 정보(EXIF 위치 등) 지우기 테스트(KAN-41).

진짜 사진 대신 파일 구조만 맞춘 가짜 바이트를 써요. 위치 정보 자리에는 "GPS-SECRET"이라는 표시 글자를 넣고,
지운 뒤 그 글자가 남았는지 봐요. 실제 위치 값은 넣지 않아요.
"""

import struct

import pytest

from app.image_meta import ImageMetadataError, strip_metadata
from tests.helpers import FAKE_JPEG, FAKE_PNG, JFIF, SOS, jpeg_segment, png_chunk

SECRET = b"GPS-SECRET"


# --- JPEG ---


def test_jpeg_drops_exif_xmp_comment_and_trailing_images():
    exif = jpeg_segment(0xE1, b"Exif\x00\x00" + SECRET)
    xmp = jpeg_segment(0xE1, b"http://ns.adobe.com/xap/1.0/\x00" + SECRET)
    icc = jpeg_segment(0xE2, b"ICC_PROFILE\x00\x01\x01color")
    mpf = jpeg_segment(0xE2, b"MPF\x00" + SECRET)
    comment = jpeg_segment(0xFE, SECRET)
    table = jpeg_segment(0xDB, b"\x00" + b"\x01" * 64)
    trailing = b"\xff\xd8" + jpeg_segment(0xE1, b"Exif\x00\x00" + SECRET) + b"\xff\xd9"  # 뒤에 붙은 보조 사진
    data = b"\xff\xd8" + JFIF + exif + xmp + icc + mpf + comment + table + SOS + b"pixels" + b"\xff\xd9" + trailing

    out = strip_metadata(data, "image/jpeg")

    assert SECRET not in out
    assert out == b"\xff\xd8" + JFIF + icc + table + SOS + b"pixels" + b"\xff\xd9"


def test_jpeg_without_metadata_is_unchanged():
    assert strip_metadata(FAKE_JPEG, "image/jpeg") == FAKE_JPEG


@pytest.mark.parametrize(
    "data",
    [
        b"\xff\xd8\xff\xe0" + b"0" * 100,  # 덩어리 길이가 파일보다 길어요.
        b"\xff\xd8" + JFIF + SOS + b"pixels",  # 끝 표시가 없어요.
        b"\xff\xd8",
    ],
)
def test_broken_jpeg_is_rejected(data):
    with pytest.raises(ImageMetadataError):
        strip_metadata(data, "image/jpeg")


# --- PNG ---


def test_png_drops_text_and_exif_chunks():
    data = (
        FAKE_PNG[:-12]  # IEND 앞
        + png_chunk(b"eXIf", SECRET)
        + png_chunk(b"tEXt", b"Comment\x00" + SECRET)
        + png_chunk(b"iTXt", b"XML:com.adobe.xmp\x00\x00\x00\x00\x00" + SECRET)
        + png_chunk(b"IEND", b"")
    )
    out = strip_metadata(data, "image/png")
    assert SECRET not in out
    assert out == FAKE_PNG


def test_png_without_end_is_rejected():
    with pytest.raises(ImageMetadataError):
        strip_metadata(FAKE_PNG[:-12], "image/png")


# --- WebP ---


def webp_chunk(kind: bytes, payload: bytes) -> bytes:
    return kind + struct.pack("<I", len(payload)) + payload + (b"\x00" if len(payload) % 2 else b"")


def webp(*chunks: bytes) -> bytes:
    body = b"WEBP" + b"".join(chunks)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def test_webp_drops_exif_and_xmp_and_fixes_flags():
    vp8x = webp_chunk(b"VP8X", bytes([0x08 | 0x04]) + b"\x00" * 9)  # EXIF, XMP 있음 표시
    image = webp_chunk(b"VP8L", b"\x2f" + b"1" * 8)
    data = webp(vp8x, image, webp_chunk(b"EXIF", SECRET), webp_chunk(b"XMP ", SECRET + b"!"))

    out = strip_metadata(data, "image/webp")

    assert SECRET not in out
    assert out == webp(webp_chunk(b"VP8X", b"\x00" * 10), image)


# --- HEIC ---


def box(kind: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", 8 + len(payload)) + kind + payload


def full_box(kind: bytes, version: int, payload: bytes) -> bytes:
    return box(kind, bytes([version, 0, 0, 0]) + payload)


def infe(item_id: int, item_type: bytes, extra: bytes = b"") -> bytes:
    return full_box(b"infe", 2, struct.pack(">HH", item_id, 0) + item_type + b"\x00" + extra)


def fake_heic() -> tuple[bytes, bytes, bytes, bytes]:
    """사진(1번), Exif(2번), XMP(3번) 항목이 mdat에 든 HEIC 모양 바이트."""
    image = b"hevc-pixels"
    exif = b"\x00\x00\x00\x06Exif\x00\x00MM\x00\x2a" + SECRET
    xmp = b"<x:xmpmeta>" + SECRET + b"</x:xmpmeta>"
    ftyp = box(b"ftyp", b"heic\x00\x00\x00\x00mif1heic")

    def build(offsets: tuple[int, int, int]) -> bytes:
        iinf = full_box(
            b"iinf", 0, struct.pack(">H", 3) + infe(1, b"hvc1") + infe(2, b"Exif") + infe(3, b"mime", b"application/rdf+xml\x00")
        )
        entries = b"".join(
            struct.pack(">HHHII", item_id, 0, 1, offset, len(content))
            for item_id, offset, content in zip((1, 2, 3), offsets, (image, exif, xmp), strict=True)
        )
        # 버전 0: offset 4바이트, length 4바이트, base_offset 0바이트
        iloc = full_box(b"iloc", 0, bytes([0x44, 0x00]) + struct.pack(">H", 3) + entries)
        meta = full_box(b"meta", 0, full_box(b"hdlr", 0, b"\x00" * 4 + b"pict" + b"\x00" * 13) + iinf + iloc)
        return ftyp + meta + box(b"mdat", image + exif + xmp)

    head = len(build((0, 0, 0))) - len(image + exif + xmp)
    offsets = (head, head + len(image), head + len(image) + len(exif))
    return build(offsets), image, exif, xmp


def test_heic_blanks_exif_and_xmp_items_in_place():
    data, image, exif, xmp = fake_heic()

    out = strip_metadata(data, "image/heic")

    assert SECRET not in out
    assert len(out) == len(data)  # 길이가 같아서 다른 항목의 위치가 그대로예요.
    assert image in out
    assert b"MM\x00\x2a" in out  # 빈 EXIF 머리는 남아서, 읽는 쪽이 깨진 파일로 보지 않아요.


def test_heic_without_meta_is_rejected():
    with pytest.raises(ImageMetadataError):
        strip_metadata(box(b"ftyp", b"heic\x00\x00\x00\x00") + box(b"mdat", b"x"), "image/heic")
