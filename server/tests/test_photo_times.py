"""찍은 시각을 맞춰 잇기 사진을 골라 주는 API와 규칙 테스트(KAN-143)."""

from datetime import datetime

import pytest
from sqlalchemy import select

from app import photo_times
from app.config import get_settings
from app.models import PhotoTimes
from app.time_match import match_minutes
from tests.helpers import join
from tests.test_candidates import candidates, confirm, room_status, share_all
from tests.test_closing import MINJI_PHONE, WOOKYUNG_PHONE, register_phone
from tests.test_me import MINJI, WOOKYUNG
from tests.test_photos import submit, upload_many


def at(text):
    """ "05-03 19:00"(한국 시각) → epoch 분"""
    return int(datetime.fromisoformat(f"2026-{text}:00+09:00").timestamp() // 60)


def send(client, headers, room, minutes, consent=True):
    return client.put(
        f"/rooms/{room['id']}/photo-times", headers=headers, json={"minutes": minutes, "consent": consent}
    )


def read(client, headers, room):
    return client.get(f"/rooms/{room['id']}/photo-times", headers=headers)


def stored(db_sessionmaker):
    with db_sessionmaker() as session:
        return {row.user_id: row for row in session.scalars(select(PhotoTimes))}


# --- 규칙 ---


def test_match_within_thirty_minutes():
    start = at("05-03 19:00")

    assert match_minutes([start], [start + 30]) == [start]
    assert match_minutes([start], [start + 31]) == []
    assert match_minutes([], [start]) == []


def test_burst_takes_one_place():
    start = at("05-03 19:00")

    # 같은 5분에 찍은 연사는 한 장만 나와요.
    assert len(match_minutes([start, start + 1, start + 2, start + 3], [start, start + 1, start + 2])) == 1


def test_both_sides_get_the_same_moments():
    mine = [at("05-03 19:00"), at("05-03 19:20"), at("05-03 20:10"), at("06-07 13:00"), at("08-01 09:00")]
    friend = [at("05-03 19:02"), at("05-03 19:26"), at("05-03 20:01"), at("06-07 13:12"), at("09-01 09:00")]

    a, b = match_minutes(mine, friend), match_minutes(friend, mine)

    assert len(a) == len(b) == 4
    assert all(abs(x - y) <= 30 for x, y in zip(a, b, strict=True))


def test_meetings_take_turns_and_lone_match_comes_last():
    big = [at("05-03 12:00") + 10 * i for i in range(12)]
    small = [at("07-05 18:00") + 10 * i for i in range(3)]
    lone = [at("12-20 08:00")]

    ranked = match_minutes(big + small + lone, big + small + lone)

    assert len(ranked) == 16
    assert set(ranked[:6]) & set(small)  # 큰 만남이 자리를 다 차지하지 않아요.
    assert ranked[-1] == lone[0]  # 한 번만 겹친 때는 우연일 수 있어서 맨 뒤예요.


# --- 두 사람 흐름 ---


def test_first_waits_then_both_get_their_own_times(client, full_room, wookyung, minji, push_sender):
    register_phone(client, wookyung, WOOKYUNG_PHONE)
    register_phone(client, minji, MINJI_PHONE)
    together, only_minji, only_wookyung = at("05-03 19:00"), at("05-10 12:00"), at("06-10 12:00")

    assert read(client, minji, full_room).json() == {"status": "not_sent", "minutes": []}
    first = send(client, minji, full_room, [only_minji, together])
    assert first.status_code == 200
    assert first.json() == {"status": "waiting", "minutes": []}
    assert push_sender.types_for(WOOKYUNG_PHONE) == ["photo_times_waiting"]

    second = send(client, wookyung, full_room, [together + 4, only_wookyung])
    assert second.json() == {"status": "ready", "minutes": [together + 4]}  # 내 시각만 와요.
    assert push_sender.types_for(MINJI_PHONE) == ["photo_times_ready"]
    assert read(client, minji, full_room).json() == {"status": "ready", "minutes": [together]}

    # 다시 보내도 알림은 또 가지 않아요.
    send(client, wookyung, full_room, [together + 4])
    assert push_sender.types_for(MINJI_PHONE) == ["photo_times_ready"]


def test_ready_with_nothing_in_common(client, full_room, wookyung, minji):
    send(client, minji, full_room, [at("05-03 19:00")])

    assert send(client, wookyung, full_room, [at("06-03 19:00")]).json() == {"status": "ready", "minutes": []}


def test_friend_who_already_submitted_is_matched_by_submitted_photos(
    client, full_room, wookyung, minji, storage, push_sender
):
    """시각을 안 보내는 옛 앱 친구와도, 낸 사진의 촬영 시각으로 맞춰요."""
    register_phone(client, wookyung, WOOKYUNG_PHONE)
    ids = upload_many(client, wookyung, full_room, ["2026-05-03T19:00:00+09:00", "2026-07-01T10:00:00+09:00"])
    assert submit(client, wookyung, full_room, ids[:1]).status_code == 200

    result = send(client, minji, full_room, [at("05-03 19:05"), at("07-01 10:00")])

    assert result.json() == {"status": "ready", "minutes": [at("05-03 19:05")]}  # 내지 않은 사진과는 맞추지 않아요.
    assert push_sender.types_for(WOOKYUNG_PHONE) == []


def test_submitted_photos_win_over_the_sent_list(client, full_room, wookyung, minji, storage):
    send(client, wookyung, full_room, [at("05-03 19:00"), at("07-01 10:00")])
    send(client, minji, full_room, [at("05-03 19:00"), at("07-01 10:00")])
    ids = upload_many(client, wookyung, full_room, ["2026-07-01T10:00:00+09:00"])
    submit(client, wookyung, full_room, ids)

    assert read(client, minji, full_room).json()["minutes"] == [at("07-01 10:00")]


# --- 받지 않는 요청 ---


def test_consent_is_required(client, full_room, minji, db_sessionmaker):
    for consent in (False, None):
        response = send(client, minji, full_room, [at("05-03 19:00")], consent=consent)
        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "photo_times_consent_required"
    assert stored(db_sessionmaker) == {}


def test_only_members(client, full_room, junho):
    assert send(client, junho, full_room, []).json()["detail"]["code"] == "not_room_member"
    assert read(client, junho, full_room).json()["detail"]["code"] == "not_room_member"


def test_not_after_submitting(client, full_room, minji, storage):
    ids = upload_many(client, minji, full_room, ["2026-05-03T19:00:00+09:00"])
    submit(client, minji, full_room, ids)

    response = send(client, minji, full_room, [at("05-03 19:00")])
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "already_submitted"


def test_too_many_minutes(client, full_room, minji):
    assert send(client, minji, full_room, [0] * (photo_times.MAX_MINUTES + 1)).status_code == 422


def test_keeps_target_year_only(client, full_room, minji, db_sessionmaker):
    first, last = at("01-01 00:00"), at("12-31 23:59")
    send(client, minji, full_room, [last, first, first, first - 1, last + 1, -5, 10**15])

    assert stored(db_sessionmaker)[MINJI].minutes == [first, last]


def test_probing_is_limited(client, full_room, wookyung, minji, db_sessionmaker):
    """목록을 계속 바꿔 보내며 친구가 언제 사진을 찍었는지 알아낼 수 없어요."""
    start = at("05-03 00:00")
    send(client, wookyung, full_room, [start + 60 * 24 * i for i in range(200)])
    assert len(send(client, minji, full_room, [start + 60 * 24 * i for i in range(200)]).json()["minutes"]) == 120

    for i in range(photo_times.MAX_CHANGES + 5):
        response = send(client, minji, full_room, [start + 60 * 24 * i])
        assert response.status_code == 200
    row = stored(db_sessionmaker)[MINJI]
    assert row.changes == photo_times.MAX_CHANGES
    assert row.minutes == [start + 60 * 24 * (photo_times.MAX_CHANGES - 2)]
    assert response.json()["minutes"] == row.minutes


# --- 지우기 ---


@pytest.fixture
def both_sent(client, full_room, wookyung, minji):
    send(client, wookyung, full_room, [at("05-03 19:00")])
    send(client, minji, full_room, [at("05-03 19:00")])
    return full_room


def test_leaving_deletes_only_mine(client, both_sent, wookyung, minji, storage, db_sessionmaker):
    assert client.post(f"/rooms/{both_sent['id']}/leave", headers=minji).status_code == 200
    assert set(stored(db_sessionmaker)) == {WOOKYUNG}
    assert read(client, wookyung, both_sent).json()["status"] == "waiting"

    # 같은 초대 코드로 들어온 다음 친구를 기다려요.
    client.post(f"/rooms/{both_sent['id']}/leave", headers=wookyung)
    assert stored(db_sessionmaker) == {}


def test_delete_my_photos_deletes_times(client, both_sent, minji, storage, db_sessionmaker):
    assert client.delete("/me/photos", headers=minji).status_code == 200
    assert set(stored(db_sessionmaker)) == {WOOKYUNG}


def test_account_deletion_deletes_times(client, both_sent, minji, storage, auth_admin, db_sessionmaker):
    assert client.request("DELETE", "/me", headers=minji).status_code == 200
    assert set(stored(db_sessionmaker)) == {WOOKYUNG}


def test_new_friend_is_not_matched_with_the_one_who_left(client, both_sent, wookyung, minji, junho, storage):
    client.post(f"/rooms/{both_sent['id']}/leave", headers=minji)
    assert join(client, junho, both_sent).status_code == 200

    assert read(client, junho, both_sent).json()["status"] == "not_sent"
    assert read(client, wookyung, both_sent).json()["status"] == "waiting"


# --- 심사용 가상 친구 (KAN-85) ---


def test_demo_friend_never_waits(client, full_room, minji, monkeypatch):
    monkeypatch.setenv("DEMO_REVIEWER_USER_IDS", MINJI)
    monkeypatch.setenv("DEMO_FRIEND_USER_ID", WOOKYUNG)
    get_settings.cache_clear()
    minutes = [at("05-03 19:00"), at("05-04 19:00")]

    result = send(client, minji, full_room, minutes).json()

    assert result["status"] == "ready"
    assert sorted(result["minutes"]) == minutes


def test_times_are_deleted_when_recap_is_ready(client, both_sent, wookyung, minji, storage, db_sessionmaker):
    room = both_sent
    for headers in (wookyung, minji):
        ids = upload_many(client, headers, room, ["2026-05-03T19:00:00+09:00"])
        submit(client, headers, room, ids)
    assert set(stored(db_sessionmaker)) == {WOOKYUNG, MINJI}  # 후보가 없으면 다시 골라야 해서 아직 남겨요.
    for headers in (wookyung, minji):
        share_all(client, headers, room)
    for headers in (wookyung, minji):
        for item in candidates(client, headers, room)["items"]:
            confirm(client, headers, room, item["candidate_id"], "same_moment")

    assert room_status(client, minji, room) == "recap_ready"
    assert stored(db_sessionmaker) == {}
