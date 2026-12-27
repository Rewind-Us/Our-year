"""사람 마스크 테스트(KAN-45).

사진을 올릴 때 사람 마스크(흑백 PNG, 사람=흰색)를 같이 받아 저장하고, 분석 워커가 모델에 넘기는지 확인해요.
모델이 마스크 조각을 점수에서 빼는 계산은 tests/test_linking_model.py(torch 필요)가 확인해요.

등장인물과 준비물(client, wookyung, minji, full_room, storage)은 conftest.py에 있어요.
"""

import io
from collections import Counter
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from PIL import Image, ImageDraw
from sqlalchemy import select

from app import linking, worker
from app.analysis import SubmittedPhoto
from app.config import Settings, get_settings
from app.main import app
from app.models import Candidate, Photo
from app.person_mask import mask_path, open_person_mask, prepare_person_mask, same_ratio
from app.storage import StorageError
from tests.helpers import FAKE_JPEG
from tests.test_linking import (  # noqa: F401
    COLORS,
    ColorEngine,
    ColorPrepared,
    model_worker,
)
from tests.test_photos import submit
from tests.test_retry_reselect import read_room


def png(size, *, person=None, mode="L") -> bytes:
    """흑백 PNG. person=(왼, 위, 오른, 아래) 네모를 흰색(사람)으로 칠해요."""
    image = Image.new(mode, size, 0)
    if person:
        ImageDraw.Draw(image).rectangle(person, fill=255 if mode == "L" else (255, 255, 255))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def photo(size=(320, 240), background="red", person=None) -> bytes:
    """배경색 사진. person 네모는 회색(사람 옷 색이라고 생각해요)으로 칠해요."""
    image = Image.new("RGB", size, COLORS[background])
    if person:
        ImageDraw.Draw(image).rectangle(person, fill=COLORS["gray"])
    out = io.BytesIO()
    image.save(out, "JPEG")
    return out.getvalue()


def upload_with_mask(client, headers, room, data, mask=None, client_photo_id="IMG_0001", captured_at=None):
    form = {"client_photo_id": client_photo_id}
    if captured_at:
        form["captured_at"] = captured_at
    files = {"file": ("photo.jpg", data, "image/jpeg")}
    if mask is not None:
        files["person_mask"] = ("mask.png", mask, "image/png")
    return client.post(f"/rooms/{room['id']}/photos", headers=headers, data=form, files=files)


def stored_mask(storage, photo_id) -> Image.Image:
    [path] = [p for p in storage.files if p.endswith(f"{photo_id}.mask.png")]
    data, content_type = storage.files[path]
    assert content_type == "image/png"
    return Image.open(io.BytesIO(data))


@pytest.fixture
def mask_limit():
    def set_limit(max_bytes: int) -> None:
        app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, person_mask_max_bytes=max_bytes)

    yield set_limit
    app.dependency_overrides.pop(get_settings, None)


# --- 올리기 ---


def test_upload_with_mask_saves_it_next_to_photo(client, full_room, wookyung, storage, db_sessionmaker):
    response = upload_with_mask(client, wookyung, full_room, photo(), png((320, 240), person=(100, 60, 220, 239)))

    assert response.status_code == 201, response.json()
    body = response.json()
    assert body["person_mask"] is True
    with db_sessionmaker() as session:
        row = session.get(Photo, body["photo_id"])
    assert row.person_mask_path == mask_path(row.storage_path)
    assert row.person_mask_path.endswith(f"/{body['photo_id']}.mask.png")
    mask = stored_mask(storage, body["photo_id"])
    assert mask.size == (320, 240)
    assert mask.mode == "1"  # 1비트로 저장해서 작아요.
    assert mask.convert("L").getpixel((150, 100)) == 255  # 사람
    assert mask.convert("L").getpixel((10, 10)) == 0  # 배경


def test_upload_without_mask_works_as_before(client, full_room, wookyung, storage, db_sessionmaker):
    response = upload_with_mask(client, wookyung, full_room, photo())

    assert response.status_code == 201
    assert response.json()["person_mask"] is False
    with db_sessionmaker() as session:
        assert session.get(Photo, response.json()["photo_id"]).person_mask_path is None
    assert not [p for p in storage.files if p.endswith(".mask.png")]


def test_smaller_mask_with_same_ratio_is_accepted(client, full_room, wookyung, storage):
    """Vision 마스크는 사진보다 작을 수 있어요. 비율만 같으면 받아요(예: 4:3 사진에 4:3 작은 마스크)."""
    response = upload_with_mask(client, wookyung, full_room, photo((320, 240)), png((64, 48), person=(0, 0, 31, 47)))

    assert response.status_code == 201, response.json()
    assert stored_mask(storage, response.json()["photo_id"]).size == (64, 48)


def test_mask_ratio_mismatch_is_rejected(client, full_room, wookyung, storage, db_sessionmaker):
    """가로 사진(4:3)에 세로 마스크(3:4) → 사진도 저장하지 않아요."""
    response = upload_with_mask(client, wookyung, full_room, photo((320, 240)), png((240, 320)))

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "person_mask_ratio_mismatch"
    assert storage.files == {}
    with db_sessionmaker() as session:
        assert session.scalars(select(Photo)).all() == []


def test_mask_ratio_compares_with_upright_photo(client, full_room, wookyung, storage):
    """회전 표시(EXIF 6 = 90도)가 있는 사진은 세운 뒤 크기(240x320)와 비교해요."""
    image = Image.new("RGB", (320, 240), COLORS["red"])
    exif = Image.Exif()
    exif[0x0112] = 6
    out = io.BytesIO()
    image.save(out, "JPEG", exif=exif.tobytes())

    response = upload_with_mask(client, wookyung, full_room, out.getvalue(), png((240, 320)))

    assert response.status_code == 201, response.json()


def test_small_ratio_difference_is_allowed():
    assert same_ratio((1280, 960), (1279, 960))  # 반올림 차이
    assert same_ratio((512, 384), (4032, 3024))
    assert not same_ratio((1280, 720), (1280, 960))  # 16:9 vs 4:3


def test_mask_too_many_bytes_is_rejected(client, full_room, wookyung, storage, mask_limit):
    mask_limit(1024)
    noisy = Image.fromarray((np.random.default_rng(0).random((240, 320)) > 0.5).astype(np.uint8) * 255)
    out = io.BytesIO()
    noisy.save(out, "PNG")
    assert len(out.getvalue()) > 1024

    response = upload_with_mask(client, wookyung, full_room, photo(), out.getvalue())

    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "person_mask_too_large"
    assert storage.files == {}


def test_mask_too_many_pixels_is_rejected(client, full_room, wookyung, storage):
    """파일은 작아도 펼치면 너무 큰 그림(4000만 화소 넘음)은 받지 않아요."""
    huge = png((8000, 6000), mode="1")
    assert len(huge) < 1024 * 1024

    response = upload_with_mask(client, wookyung, full_room, photo(), huge)

    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "person_mask_too_large"


@pytest.mark.parametrize(
    "data",
    [
        FAKE_JPEG,  # PNG가 아님
        b"\x89PNG\r\n\x1a\n" + b"0" * 50,  # 깨진 PNG
    ],
)
def test_invalid_mask_is_rejected(client, full_room, wookyung, storage, data):
    response = upload_with_mask(client, wookyung, full_room, photo(), data)

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_person_mask"
    assert storage.files == {}


def test_large_mask_is_shrunk_like_photo(client, full_room, wookyung, storage):
    """사진은 긴 변 1280px로 줄여 저장해요. 마스크도 같은 크기로 줄여요."""
    response = upload_with_mask(
        client, wookyung, full_room, photo((2000, 1500)), png((2000, 1500), person=(0, 0, 999, 1499))
    )

    assert response.status_code == 201, response.json()
    mask = stored_mask(storage, response.json()["photo_id"]).convert("L")
    assert mask.size == (1280, 960)
    assert mask.getpixel((100, 500)) == 255
    assert mask.getpixel((1200, 500)) == 0


def test_gray_values_are_split_at_half():
    """모델처럼 127 넘으면 사람, 아니면 배경으로 나눠 저장해요."""
    image = Image.new("L", (4, 3), 0)
    image.putpixel((0, 0), 128)
    image.putpixel((1, 0), 127)
    out = io.BytesIO()
    image.save(out, "PNG")

    saved = Image.open(io.BytesIO(prepare_person_mask(out.getvalue(), (4, 3), 1280))).convert("L")

    assert saved.getpixel((0, 0)) == 255
    assert saved.getpixel((1, 0)) == 0


def test_reupload_keeps_first_answer(client, full_room, wookyung, storage):
    """같은 client_photo_id로 다시 올리면 처음 사진을 돌려줘요. 처음에 마스크가 없었으면 person_mask는 false예요."""
    first = upload_with_mask(client, wookyung, full_room, photo())
    again = upload_with_mask(client, wookyung, full_room, photo(), png((320, 240)))

    assert again.status_code == 200
    assert again.json() == first.json()
    assert again.json()["person_mask"] is False


def test_mask_upload_failure_removes_photo(client, full_room, wookyung, storage):
    """마스크 저장이 실패하면 방금 올린 사진도 지우고 503이에요. 앱은 같은 client_photo_id로 다시 올리면 돼요."""
    original = storage.upload

    def fail_on_mask(path, data, content_type):
        if path.endswith(".mask.png"):
            raise linking_storage_error()
        original(path, data, content_type)

    storage.upload = fail_on_mask
    response = upload_with_mask(client, wookyung, full_room, photo(), png((320, 240)))

    assert response.status_code == 503
    assert storage.files == {}


def linking_storage_error():
    return StorageError("마스크 저장 실패(테스트)")


def test_leave_room_deletes_masks(client, full_room, wookyung, storage):
    upload_with_mask(client, wookyung, full_room, photo(), png((320, 240)))
    assert len(storage.files) == 2

    response = client.post(f"/rooms/{full_room['id']}/leave", headers=wookyung)

    assert response.status_code == 200, response.json()
    assert storage.files == {}


def test_delete_me_deletes_masks_in_my_rooms(client, full_room, wookyung, minji, storage, auth_admin):
    """계정을 지우면 내 사진과 마스크가 지워져요. 친구 것은 앨범에 남아요(12/10 대흠 결정)."""
    upload_with_mask(client, wookyung, full_room, photo(), png((320, 240)))
    upload_with_mask(client, minji, full_room, photo(), png((320, 240)))
    assert len([p for p in storage.files if p.endswith(".mask.png")]) == 2

    response = client.delete("/me", headers=minji)

    assert response.status_code == 200, response.json()
    assert len(storage.files) == 2  # 우경의 사진과 마스크
    assert len([p for p in storage.files if p.endswith(".mask.png")]) == 1


# --- 분석 워커 ---


class BackgroundColorEngine(ColorEngine):
    """사진에서 가장 많은 색으로 점수를 줘요. 마스크가 있으면 사람(흰색) 부분은 빼고 세요.

    진짜 모델처럼 "사람 조각을 빼고 배경끼리 비교"하는 흐름을 가볍게 흉내 내요.
    """

    def prepare(self, images, needs_glob=True):
        pairs = list(images)
        self.masks = [mask for _, mask in pairs]
        names = {value: name for name, value in COLORS.items()}
        colors = []
        for image, mask in pairs:
            small = image.convert("RGB").resize((32, 24), Image.Resampling.NEAREST)
            person = mask.resize((32, 24), Image.Resampling.NEAREST) if mask is not None else None
            counts = Counter(
                min(names, key=lambda c: sum((x - y) ** 2 for x, y in zip(c, small.getpixel((x, y)))))
                for x in range(32)
                for y in range(24)
                if person is None or person.getpixel((x, y)) <= 127
            )
            colors.append(names[counts.most_common(1)[0][0]])
        self.prepared_counts.append(len(pairs))
        self.last = ColorPrepared(colors, self.table)
        return self.last


# 회색 옷을 입은 친구가 화면 가운데 크게(60% 넘게) 나와요. 배경은 우경이 빨강, 민지가 파랑(다른 가게).
PERSON_BOX = (40, 0, 279, 239)


def upload_people(client, headers, room, background, mask):
    """같은 가게에서 두 장. 한 사람당 한 장이면 서로 1등이라 확인 질문 짝이 생겨서, 두 장씩 올려요."""
    ids = []
    for index in range(2):
        response = upload_with_mask(
            client,
            headers,
            room,
            photo(background=background, person=PERSON_BOX),
            png((320, 240), person=PERSON_BOX) if mask else None,
            client_photo_id=f"IMG_{index}",
            captured_at=f"2026-07-04T19:0{index}:00+09:00",
        )
        assert response.status_code == 201, response.json()
        ids.append(response.json()["photo_id"])
    return ids


@pytest.mark.parametrize("with_mask", [False, True])
def test_worker_excludes_people_with_mask(
    client, full_room, wookyung, minji, model_worker, db_sessionmaker, with_mask  # noqa: F811
):
    """같은 친구가 크게 나온 두 사진, 배경은 다른 가게.

    마스크가 없으면 사람(회색)끼리 같아 보여 후보가 돼요(잘못 묶임). 마스크가 있으면 배경(빨강, 파랑)만 비교해 후보가 아니에요.
    """
    engine = BackgroundColorEngine()
    linking.set_linking_engine(engine)
    mine = upload_people(client, wookyung, full_room, "red", with_mask)
    theirs = upload_people(client, minji, full_room, "blue", with_mask)
    submit(client, wookyung, full_room, mine)
    submit(client, minji, full_room, theirs)

    assert worker.run_once(db_sessionmaker, model_worker) is True

    assert [mask is not None for mask in engine.masks] == [with_mask] * 4
    with db_sessionmaker() as session:
        candidates = session.scalars(select(Candidate)).all()
    if with_mask:
        assert candidates == []
        assert read_room(client, wookyung, full_room)["status"] == "no_candidates"
    else:
        assert len(candidates) == 1  # 네 장이 모두 "회색"으로 보여 한 묶음


def test_find_candidates_passes_masks_and_skips_broken_one():
    """마스크가 깨졌거나 받지 못하면 그 사진은 마스크 없이 분석해요(분석 전체를 실패시키지 않아요)."""
    files = {
        "r/a/a1.jpg": photo(background="red"),
        "r/a/a1.mask.png": png((320, 240), person=(0, 0, 10, 10)),
        "r/b/b1.jpg": photo(background="red"),
        "r/b/b1.mask.png": b"broken",
        "r/b/b2.jpg": photo(background="red"),
    }
    base = datetime(2026, 7, 4, 10, 0, tzinfo=UTC)
    photos = [
        SubmittedPhoto("a1", "a", base, "r/a/a1.jpg", "r/a/a1.mask.png"),
        SubmittedPhoto("b1", "b", base + timedelta(minutes=1), "r/b/b1.jpg", "r/b/b1.mask.png"),
        SubmittedPhoto("b2", "b", base + timedelta(minutes=2), "r/b/b2.jpg", "r/b/missing.mask.png"),
    ]

    def load(path):
        if path not in files:
            raise linking_storage_error()
        return files[path]

    engine = ColorEngine()
    [draft] = linking.find_model_candidates(photos, load, engine)

    assert sorted(draft.photo_ids) == ["a1", "b1", "b2"]
    assert [mask is not None for mask in engine.masks] == [True, False, False]
    assert engine.masks[0].mode == "L"


def test_open_person_mask_handles_missing():
    assert open_person_mask(None) is None
    assert open_person_mask(b"") is None
    assert open_person_mask(b"nope") is None
