"""푸시 토큰 등록과 알림 보내기 테스트(KAN-48).

진짜 Expo 대신 conftest.py의 MemoryPushSender가 보낸 알림을 모아요.
"""

import httpx
import pytest
from sqlalchemy import select

from app import push
from app.models import PushToken
from app.push import ExpoPushSender, OutgoingPush, PushMessage
from tests.test_candidates import analyzed, candidates, confirm, share_all
from tests.test_closing import MINJI_PHONE, WOOKYUNG_PHONE, register_phone
from tests.helpers import join
from tests.test_photos import submit, upload_many


@pytest.fixture
def phones(client, wookyung, minji):
    register_phone(client, wookyung, WOOKYUNG_PHONE)
    register_phone(client, minji, MINJI_PHONE)


def tokens_of(db_sessionmaker):
    with db_sessionmaker() as session:
        return {row.token: row.user_id for row in session.scalars(select(PushToken))}


# --- 토큰 등록 ---


def test_register_token(client, wookyung, db_sessionmaker):
    response = client.post("/me/push-tokens", headers=wookyung, json={"token": WOOKYUNG_PHONE, "platform": "ios"})

    assert response.status_code == 200
    assert response.json() == {"token": WOOKYUNG_PHONE, "platform": "ios", "registered": True}
    assert list(tokens_of(db_sessionmaker)) == [WOOKYUNG_PHONE]


def test_register_twice_keeps_one_row(client, wookyung, db_sessionmaker):
    register_phone(client, wookyung, WOOKYUNG_PHONE)
    register_phone(client, wookyung, WOOKYUNG_PHONE)

    assert len(tokens_of(db_sessionmaker)) == 1


def test_same_phone_new_account_moves_token(client, wookyung, minji, db_sessionmaker):
    from tests.test_me import MINJI

    register_phone(client, wookyung, WOOKYUNG_PHONE)
    register_phone(client, minji, WOOKYUNG_PHONE)

    assert tokens_of(db_sessionmaker) == {WOOKYUNG_PHONE: MINJI}


def test_wrong_token_shape_is_422(client, wookyung):
    response = client.post("/me/push-tokens", headers=wookyung, json={"token": "apns-device-token-abc"})

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_push_token"


def test_delete_token(client, wookyung, db_sessionmaker):
    register_phone(client, wookyung, WOOKYUNG_PHONE)

    response = client.request("DELETE", "/me/push-tokens", headers=wookyung, json={"token": WOOKYUNG_PHONE})

    assert response.status_code == 200
    assert response.json()["registered"] is False
    assert tokens_of(db_sessionmaker) == {}


def test_cannot_delete_someone_elses_token(client, wookyung, minji, db_sessionmaker):
    register_phone(client, wookyung, WOOKYUNG_PHONE)

    client.request("DELETE", "/me/push-tokens", headers=minji, json={"token": WOOKYUNG_PHONE})

    assert WOOKYUNG_PHONE in tokens_of(db_sessionmaker)


def test_register_needs_login(client):
    assert client.post("/me/push-tokens", json={"token": WOOKYUNG_PHONE}).status_code == 401


# --- 알림 보내는 때 ---


def test_friend_joined_goes_to_owner(client, room, wookyung, minji, phones, push_sender):
    """친구가 초대 코드로 들어오면 방장에게만 알림이 가요(KAN-129). 같은 사람이 다시 눌러도 또 가지 않아요."""
    assert join(client, minji, room).status_code == 200
    assert join(client, minji, room).status_code == 200

    assert push_sender.types_for(WOOKYUNG_PHONE) == ["friend_joined"]
    assert push_sender.types_for(MINJI_PHONE) == []
    message = push_sender.sent[0][1]
    assert message.title == "민지님이 들어왔어요"
    assert message.room_id == room["id"]


def test_friend_submitted_goes_to_friend(client, full_room, wookyung, minji, storage, phones, push_sender):
    ids = upload_many(client, wookyung, full_room, ["2026-12-14T12:00:00+09:00"])

    submit(client, wookyung, full_room, ids)

    assert push_sender.types_for(MINJI_PHONE) == ["friend_submitted"]
    assert push_sender.types_for(WOOKYUNG_PHONE) == []
    message = push_sender.sent[0][1]
    assert message.title == "우경님이 사진을 골랐어요"
    assert message.room_id == full_room["id"]


def test_analysis_finished_goes_to_both(client, full_room, wookyung, minji, storage, phones, push_sender):
    analyzed(client, full_room, wookyung, minji)

    assert push_sender.types_for(WOOKYUNG_PHONE) == ["friend_submitted", "analysis_finished"]
    assert push_sender.types_for(MINJI_PHONE) == ["friend_submitted", "analysis_finished"]
    finished = [m for _, m in push_sender.sent if m.type == "analysis_finished"][0]
    assert finished.title == "같이 보낸 순간을 찾았어요"


def test_no_candidates_message(client, full_room, wookyung, minji, storage, phones, push_sender):
    january, june = ["2026-01-01T09:00:00+09:00"], ["2026-06-01T09:00:00+09:00"]
    analyzed(client, full_room, wookyung, minji, mine=january, theirs=june)

    finished = [m for _, m in push_sender.sent if m.type == "analysis_finished"]
    assert {m.title for m in finished} == {"이번엔 같은 순간을 찾지 못했어요"}


def test_review_flow_pushes(client, full_room, wookyung, minji, storage, phones, push_sender):
    analyzed(client, full_room, wookyung, minji)
    push_sender.sent.clear()

    share_all(client, wookyung, full_room)  # 우경: 공개 다 정함 → 아직 같은 순간 답할 후보는 없음(민지 대기)
    assert push_sender.types_for(MINJI_PHONE) == ["friend_reviewed"]

    share_all(client, minji, full_room)  # 민지: 공개 다 정함 → 이제 둘 다 같은 순간 답할 차례라 알림 없음
    assert push_sender.types_for(WOOKYUNG_PHONE) == []

    ids = [item["candidate_id"] for item in candidates(client, wookyung, full_room)["items"]]
    for cid in ids:
        confirm(client, wookyung, full_room, cid, "same_moment")
    assert push_sender.types_for(MINJI_PHONE) == ["friend_reviewed", "friend_reviewed"]

    for cid in ids:
        confirm(client, minji, full_room, cid, "same_moment")
    # 마지막으로 답한 민지 말고 우경에게 "회고 카드가 준비됐어요"
    assert push_sender.types_for(WOOKYUNG_PHONE) == ["recap_ready"]
    assert push_sender.types_for(MINJI_PHONE) == ["friend_reviewed", "friend_reviewed"]


def test_no_push_when_nobody_registered(client, full_room, wookyung, minji, storage, push_sender):
    analyzed(client, full_room, wookyung, minji)

    assert push_sender.sent == []


def test_failed_request_sends_nothing(client, full_room, wookyung, minji, storage, phones, push_sender):
    """제출이 실패하면(커밋 안 됨) 알림도 안 가요."""
    response = submit(client, wookyung, full_room, ["not-a-photo"])

    assert response.status_code == 422
    assert push_sender.sent == []


# --- Expo로 보내기 ---


def test_expo_sender_payload_and_dead_token(monkeypatch, client, wookyung, db_sessionmaker):
    register_phone(client, wookyung, WOOKYUNG_PHONE)
    calls = []

    def fake_post(url, json, headers, timeout):
        calls.append((url, json, headers))
        return httpx.Response(200, json={"data": [{"status": "error", "details": {"error": "DeviceNotRegistered"}}]})

    monkeypatch.setattr(push.httpx, "post", fake_post)
    engine = db_sessionmaker.kw["bind"]
    sender = ExpoPushSender(access_token="expo-secret")
    message = PushMessage("recap_ready", "회고 카드가 준비됐어요", "같이 보낸 순간을 모아 봤어요.", "room-1")

    sender._send_now([OutgoingPush(message=message, tokens=[WOOKYUNG_PHONE], engine=engine)])

    url, payload, headers = calls[0]
    assert url == "https://exp.host/--/api/v2/push/send"
    assert headers["Authorization"] == "Bearer expo-secret"
    assert payload == [
        {
            "to": WOOKYUNG_PHONE,
            "title": "회고 카드가 준비됐어요",
            "body": "같이 보낸 순간을 모아 봤어요.",
            "data": {"type": "recap_ready", "room_id": "room-1"},
            "sound": "default",
        }
    ]
    assert tokens_of(db_sessionmaker) == {}  # 앱이 지워진 휴대폰의 토큰은 지워요.


def test_expo_sender_never_raises(monkeypatch):
    def broken_post(*args, **kwargs):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(push.httpx, "post", broken_post)
    message = PushMessage("recap_ready", "t", "b", "room-1")

    ExpoPushSender()._send_now([OutgoingPush(message=message, tokens=[WOOKYUNG_PHONE])])  # 예외 없이 끝나요.
