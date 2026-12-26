"""App Store 심사용 가상 친구 테스트(KAN-85). 우경을 심사 계정, 민지를 가상 친구로 써요."""

import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.models import Photo, Room, RoomClosure
from tests.helpers import JUNHO, onboard
from tests.test_candidates import candidates, confirm, share_all
from tests.test_me import MINJI, WOOKYUNG
from tests.test_photos import submit, upload_many

TIMES = ["2026-12-14T12:00:00+09:00", "2026-12-24T19:00:00+09:00"]


@pytest.fixture
def demo_on(monkeypatch):
    monkeypatch.setenv("DEMO_REVIEWER_USER_IDS", WOOKYUNG)
    monkeypatch.setenv("DEMO_FRIEND_USER_ID", MINJI)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_reviewer_reaches_recap_and_share_link_alone(client, demo_on, wookyung, minji, storage):
    room = client.post("/rooms", headers=wookyung).json()
    assert len(room["members"]) == 2  # 가상 친구가 바로 들어와요.

    ids = upload_many(client, wookyung, room, TIMES)
    files_before = len(storage.files)
    submitted = submit(client, wookyung, room, ids)
    assert submitted.status_code == 200
    assert submitted.json()["status"] in ("analyzing", "reviewing")
    assert len(storage.files) == files_before + len(ids)  # 친구 사진은 우경 사진의 복사본이에요.

    items = candidates(client, wookyung, room)["items"]
    assert items, "같은 사진이라 후보가 나와야 해요"
    share_all(client, wookyung, room)
    for item in candidates(client, wookyung, room)["items"]:
        assert item["partner_visibility"] == "approved"
        assert confirm(client, wookyung, room, item["candidate_id"], "same_moment").status_code == 200
    assert client.get(f"/rooms/{room['id']}", headers=wookyung).json()["status"] == "recap_ready"
    assert len(client.get(f"/rooms/{room['id']}/recap", headers=wookyung).json()["items"]) == len(items)

    link = client.post(f"/rooms/{room['id']}/share-links", headers=wookyung).json()
    assert link["link_status"] == "active"


@pytest.mark.parametrize("how", ["account", "leave"])
def test_reviewer_leaving_deletes_friend_copies_too(
    client, demo_on, wookyung, minji, storage, auth_admin, db_sessionmaker, how
):
    # 가상 친구 사진은 심사 계정 사진의 사본이라, 심사 계정이 떠나면 사본과 방도 남기지 않아요(KAN-91).
    room = client.post("/rooms", headers=wookyung).json()
    submit(client, wookyung, room, upload_many(client, wookyung, room, TIMES))
    assert len(storage.files) == 4

    if how == "account":
        assert client.request("DELETE", "/me", headers=wookyung).status_code == 200
    else:
        assert client.post(f"/rooms/{room['id']}/leave", headers=wookyung).json()["closed"] is True

    assert not storage.files
    with db_sessionmaker() as session:
        for model in (Photo, Room, RoomClosure):
            assert session.scalar(select(func.count()).select_from(model)) == 0


def test_other_users_are_untouched(client, demo_on, minji, storage):
    junho = onboard(client, JUNHO, "준호")
    room = client.post("/rooms", headers=junho).json()
    assert len(room["members"]) == 1
    ids = upload_many(client, junho, room, TIMES)
    assert submit(client, junho, room, ids).json()["status"] == "awaiting_submission"


def test_off_without_settings(client, wookyung, minji, storage):
    room = client.post("/rooms", headers=wookyung).json()
    assert len(room["members"]) == 1


def test_friend_view_is_a_different_framing_of_the_same_photo():
    import io

    from PIL import Image

    from app.demo_reviewer import friend_view

    source = Image.new("RGB", (400, 300))
    for x in range(400):
        for y in range(0, 300, 10):
            source.putpixel((x, y), (x % 256, y % 256, 120))
    buffer = io.BytesIO()
    source.save(buffer, format="JPEG")
    original = buffer.getvalue()

    view = friend_view(original, "image/jpeg")
    assert view != original
    with Image.open(io.BytesIO(view)) as image:
        assert image.size == (400, 300)  # 크기는 같고 구도만 달라요.
    assert friend_view(b"not an image", "image/jpeg") == b"not an image"
    assert friend_view(b"heic bytes", "image/heic") == b"heic bytes"
