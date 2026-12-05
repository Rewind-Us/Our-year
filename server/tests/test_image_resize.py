"""저장 전 사진 줄이기 테스트(KAN-42, app/image_resize.py)."""

import io

import pytest

pytest.importorskip("PIL", reason="Pillow가 없으면 사진 줄이기 테스트는 건너뛰어요")
from PIL import Image  # noqa: E402

from app.image_resize import shrink_image  # noqa: E402
from tests.test_photos import upload  # noqa: E402

def make_image(size, fmt="JPEG", orientation=None, mode="RGB") -> bytes:
    image = Image.new(mode, size, "red")
    exif = Image.Exif()
    if orientation:
        exif[0x0112] = orientation
    out = io.BytesIO()
    image.save(out, fmt, exif=exif.tobytes()) if orientation else image.save(out, fmt)
    return out.getvalue()


def size_of(data: bytes):
    with Image.open(io.BytesIO(data)) as image:
        return image.size


@pytest.mark.parametrize(
    ("fmt", "content_type"), [("JPEG", "image/jpeg"), ("PNG", "image/png"), ("WEBP", "image/webp")]
)
def test_big_photo_is_shrunk_to_1280(fmt, content_type):
    data = make_image((4032, 3024), fmt)
    shrunk = shrink_image(data, content_type, 1280)
    assert size_of(shrunk) == (1280, 960)
    with Image.open(io.BytesIO(shrunk)) as image:
        assert image.format == fmt


def test_small_photo_is_kept_as_is():
    data = make_image((1000, 800))
    assert shrink_image(data, "image/jpeg", 1280) is data


def test_rotation_mark_is_applied_before_exif_is_removed():
    """세로로 찍은 사진(회전 표시 6 = 90도)은 픽셀을 돌려 저장해요. EXIF는 없어져요."""
    data = make_image((2000, 1000), orientation=6)
    shrunk = shrink_image(data, "image/jpeg", 1280)
    assert size_of(shrunk) == (640, 1280)
    with Image.open(io.BytesIO(shrunk)) as image:
        assert 0x0112 not in image.getexif()


def test_small_rotated_photo_is_also_turned():
    data = make_image((400, 300), orientation=6)
    assert size_of(shrink_image(data, "image/jpeg", 1280)) == (300, 400)


def test_zero_max_edge_unreadable_file_and_heic_are_kept():
    data = make_image((3000, 2000))
    assert shrink_image(data, "image/jpeg", 0) is data
    broken = b"\xff\xd8\xff\xe0broken"
    assert shrink_image(broken, "image/jpeg", 1280) is broken
    assert shrink_image(b"heic-bytes", "image/heic", 1280) == b"heic-bytes"


def test_upload_saves_shrunk_photo(client, full_room, wookyung, storage):
    response = upload(client, wookyung, full_room, data=make_image((4032, 3024)))
    assert response.status_code == 201
    [(saved, content_type)] = storage.files.values()
    assert content_type == "image/jpeg"
    assert size_of(saved) == (1280, 960)
