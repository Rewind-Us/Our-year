"""방 나가기와 계정 삭제 테스트(KAN-48, 규칙은 12/10 대흠 결정).

규칙: 나간 사람의 사진과 답만 지우고 앨범(방)은 남은 사람에게 남아요. 남은 사람에게 friend_left 푸시를 보내요.
분석이 시작된 뒤 나갔으면 두 사람이 모두 맞다고 한 회고 카드만 남고(남은 사람 사진만), 그 방은 보기만 할 수 있어요.
마지막 사람이 나가면 방이 통째로 지워져요. 계정 삭제도 방마다 똑같이 나가기로 처리해요.
등장인물은 conftest.py: 우경(방장), 민지(친구), 준호(방 밖).
"""

import time

import jwt
import pytest
from sqlalchemy import func, select

from app.models import (
    AnalysisConsent,
    Candidate,
    CandidateResponse,
    Consent,
    Job,
    Photo,
    Profile,
    PushToken,
    Room,
    RoomClosure,
    RoomMember,
    Submission,
)
from tests.helpers import join
from tests.test_candidates import analyzed, candidates, confirm, share_all
from tests.test_me import ISSUER, MINJI, SECRET, WOOKYUNG, login_as

MINJI_PHONE = "ExponentPushToken[minji-phone]"
WOOKYUNG_PHONE = "ExponentPushToken[wookyung-phone]"


def count(db_sessionmaker, model, **where) -> int:
    with db_sessionmaker() as session:
        query = select(func.count()).select_from(model)
        for column, value in where.items():
            query = query.where(getattr(model, column) == value)
        return session.scalar(query)


def register_phone(client, headers, token):
    assert client.post("/me/push-tokens", headers=headers, json={"token": token}).status_code == 200


def apple_login_as(user_id: str) -> dict[str, str]:
    """Supabase가 Apple 로그인 사용자에게 주는 토큰 모양(app_metadata.provider = apple, 이메일 가리기 주소)."""
    now = int(time.time())
    claims = {
        "sub": user_id,
        "email": "abc123@privaterelay.appleid.com",
        "aud": "authenticated",
        "iss": ISSUER,
        "exp": now + 3600,
        "role": "authenticated",
        "app_metadata": {"provider": "apple", "providers": ["apple"]},
    }
    return {"Authorization": f"Bearer {jwt.encode(claims, SECRET, algorithm='HS256')}"}


@pytest.fixture
def busy_room(client, full_room, wookyung, minji, storage):
    """사진을 내고 분석이 끝나 후보까지 있는 방."""
    analyzed(client, full_room, wookyung, minji)
    share_all(client, wookyung, full_room)
    assert len(storage.files) == 5
    return full_room


@pytest.fixture
def recap_room(client, full_room, wookyung, minji, storage):
    """두 사람이 모든 후보를 공개하고 같은 순간이라고 해서 회고 카드가 있는 방."""
    analyzed(client, full_room, wookyung, minji)
    share_all(client, wookyung, full_room)
    share_all(client, minji, full_room)
    for item in candidates(client, wookyung, full_room)["items"]:
        assert confirm(client, wookyung, full_room, item["candidate_id"], "same_moment").status_code == 200
        assert confirm(client, minji, full_room, item["candidate_id"], "same_moment").status_code == 200
    assert client.get(f"/rooms/{full_room['id']}", headers=wookyung).json()["status"] == "recap_ready"
    return full_room


def read_room(client, headers, room):
    response = client.get(f"/rooms/{room['id']}", headers=headers)
    assert response.status_code == 200, response.json()
    return response.json()


# --- 방 나가기 ---


@pytest.mark.parametrize(("leaver", "stayer", "leaver_id"), [("minji", "wookyung", MINJI), ("wookyung", "minji", WOOKYUNG)])
def test_leaving_keeps_album_and_removes_only_my_photos(
    request, client, busy_room, storage, db_sessionmaker, leaver, stayer, leaver_id
):
    """방장(우경)이든 친구(민지)든 나가면 나간 사람 사진만 지워지고 앨범은 남아요."""
    stayer_photos = 5 - count(db_sessionmaker, Photo, user_id=leaver_id)

    response = client.post(f"/rooms/{busy_room['id']}/leave", headers=request.getfixturevalue(leaver))

    assert response.status_code == 200
    assert response.json() == {"room_id": busy_room["id"], "closed": False}
    assert len(storage.files) == stayer_photos
    assert count(db_sessionmaker, Photo, user_id=leaver_id) == 0
    for model in (RoomMember, Submission, AnalysisConsent, CandidateResponse):
        assert count(db_sessionmaker, model, user_id=leaver_id) == 0, model.__tablename__
    room = read_room(client, request.getfixturevalue(stayer), busy_room)
    assert room["partner_left"] is True
    assert room["status"] == "no_candidates"  # 아직 맞다고 한 카드가 없어서 후보는 모두 지워져요.
    assert [m["is_me"] for m in room["members"]] == [True]
    assert count(db_sessionmaker, Job) == 0


def test_confirmed_cards_stay_with_my_photos(client, recap_room, wookyung, minji, storage):
    before = client.get(f"/rooms/{recap_room['id']}/recap", headers=wookyung).json()["items"]

    client.post(f"/rooms/{recap_room['id']}/leave", headers=minji)

    room = read_room(client, wookyung, recap_room)
    assert (room["status"], room["partner_left"]) == ("recap_ready", True)
    after = client.get(f"/rooms/{recap_room['id']}/recap", headers=wookyung).json()["items"]
    assert [item["candidate_id"] for item in after] == [item["candidate_id"] for item in before]
    for item in after:
        assert item["photos"] and all(photo["user_id"] == WOOKYUNG for photo in item["photos"])
    # 내 사진 미리보기는 그대로 열려요.
    photo_id = after[0]["photos"][0]["photo_id"]
    assert client.get(f"/rooms/{recap_room['id']}/photos/{photo_id}/preview", headers=wookyung).status_code == 200


def test_leave_tells_friend(client, busy_room, wookyung, minji, storage, push_sender):
    register_phone(client, wookyung, WOOKYUNG_PHONE)
    register_phone(client, minji, MINJI_PHONE)
    push_sender.sent.clear()

    assert client.post(f"/rooms/{busy_room['id']}/leave", headers=minji).status_code == 200

    assert push_sender.types_for(WOOKYUNG_PHONE) == ["friend_left"]
    assert push_sender.types_for(MINJI_PHONE) == []
    message = push_sender.sent[0][1]
    assert message.title == "친구가 앨범을 나갔어요"
    assert message.body == "민지님이 앨범을 나갔어요. 앨범은 그대로 볼 수 있어요."
    assert message.room_id == busy_room["id"]


def test_album_with_partner_gone_is_read_only(client, busy_room, wookyung, minji, junho, storage):
    client.post(f"/rooms/{busy_room['id']}/leave", headers=minji)

    reselect = client.post(f"/rooms/{busy_room['id']}/reselect", headers=wookyung)
    assert reselect.status_code == 409
    assert reselect.json()["detail"]["code"] == "partner_left"
    # 새 사람도 그 방에는 못 들어와요.
    assert join(client, junho, busy_room).status_code == 409


def test_last_person_leaving_deletes_album(client, recap_room, wookyung, minji, storage, db_sessionmaker):
    client.post(f"/rooms/{recap_room['id']}/leave", headers=minji)

    response = client.post(f"/rooms/{recap_room['id']}/leave", headers=wookyung)

    assert response.json() == {"room_id": recap_room["id"], "closed": True}
    assert storage.files == {}
    for model in (Room, RoomMember, Photo, Candidate, CandidateResponse, RoomClosure):
        assert count(db_sessionmaker, model) == 0, model.__tablename__
    assert client.get(f"/rooms/{recap_room['id']}", headers=wookyung).status_code == 404


def test_leaving_before_analysis_frees_the_seat(client, full_room, wookyung, minji, junho, storage):
    """사진을 고르는 중에 나가면 자리만 비어요. 같은 초대 코드로 다른 친구가 들어올 수 있어요."""
    client.post(f"/rooms/{full_room['id']}/leave", headers=minji)

    room = read_room(client, wookyung, full_room)
    assert (room["status"], room["partner_left"]) == ("awaiting_submission", False)
    assert join(client, junho, full_room).status_code == 200


def test_owner_leaving_before_analysis_hands_over_the_room(client, full_room, wookyung, minji, junho, storage):
    """방장이 나가면 남은 친구가 방장이 되고, 비어 있는 1번 자리에 새 친구가 앉아요."""
    client.post(f"/rooms/{full_room['id']}/leave", headers=wookyung)

    assert client.get(f"/invites/{full_room['invite_code']}").json()["owner_nickname"] == "민지"
    assert join(client, junho, full_room).status_code == 200
    seats = sorted(m["seat"] for m in read_room(client, minji, full_room)["members"])
    assert seats == [1, 2]


def test_owner_alone_can_leave_before_friend_joins(client, room, wookyung, db_sessionmaker, push_sender, storage):
    response = client.post(f"/rooms/{room['id']}/leave", headers=wookyung)

    assert response.status_code == 200
    assert response.json()["closed"] is True
    assert count(db_sessionmaker, Room) == 0
    assert count(db_sessionmaker, RoomClosure) == 0
    assert push_sender.sent == []
    # 초대 링크도 더는 안 열려요.
    assert client.get(f"/invites/{room['invite_code']}").status_code == 404


def test_outsider_cannot_leave(client, full_room, junho, storage):
    response = client.post(f"/rooms/{full_room['id']}/leave", headers=junho)

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "not_room_member"


def test_leave_twice_is_403(client, full_room, minji, storage):
    """앨범은 친구에게 남아 있어서, 나간 사람에게는 들어가 있지 않은 방이에요."""
    assert client.post(f"/rooms/{full_room['id']}/leave", headers=minji).status_code == 200

    response = client.post(f"/rooms/{full_room['id']}/leave", headers=minji)

    assert response.status_code == 403


def test_storage_failure_keeps_everything(client, busy_room, minji, storage, db_sessionmaker, push_sender):
    """파일을 못 지우면 DB도 그대로라 다시 누르면 돼요."""
    storage.fail_delete = True

    response = client.post(f"/rooms/{busy_room['id']}/leave", headers=minji)

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "storage_unavailable"
    assert count(db_sessionmaker, Room) == 1 and count(db_sessionmaker, Photo) == 5
    assert push_sender.sent == []

    storage.fail_delete = False
    assert client.post(f"/rooms/{busy_room['id']}/leave", headers=minji).status_code == 200


def test_other_rooms_are_untouched(client, busy_room, wookyung, minji, junho, storage, db_sessionmaker):
    other = client.post("/rooms", headers=junho).json()
    assert join(client, wookyung, other).status_code == 200

    client.post(f"/rooms/{busy_room['id']}/leave", headers=minji)

    assert read_room(client, wookyung, other)["partner_left"] is False


# --- 계정 삭제 ---


def test_delete_me_removes_my_data_and_keeps_friend_album(
    client, busy_room, wookyung, minji, storage, auth_admin, db_sessionmaker, push_sender
):
    register_phone(client, wookyung, WOOKYUNG_PHONE)
    register_phone(client, minji, MINJI_PHONE)
    push_sender.sent.clear()
    wookyung_photos = count(db_sessionmaker, Photo, user_id=WOOKYUNG)

    response = client.delete("/me", headers=minji)

    assert response.status_code == 200
    assert response.json() == {"deleted": True, "closed_rooms": 1, "apple_revoke": "not_apple_user"}
    assert len(storage.files) == wookyung_photos
    assert count(db_sessionmaker, Photo, user_id=MINJI) == 0
    for model in (Profile, Consent, PushToken):
        assert count(db_sessionmaker, model, user_id=MINJI) == 0, model.__tablename__
    assert auth_admin.deleted == [MINJI]
    # 우경의 앨범은 남고, 친구가 나갔다는 푸시를 받아요.
    assert push_sender.types_for(WOOKYUNG_PHONE) == ["friend_left"]
    assert read_room(client, wookyung, busy_room)["partner_left"] is True


def test_owner_deleting_account_keeps_friend_album(
    client, busy_room, wookyung, minji, storage, auth_admin, db_sessionmaker
):
    """방장 계정이 지워져도 DB cascade로 방이 지워지지 않게 남은 친구가 방장이 돼요."""
    assert client.delete("/me", headers=wookyung).status_code == 200

    assert read_room(client, minji, busy_room)["partner_left"] is True
    with db_sessionmaker() as session:
        assert session.get(Room, busy_room["id"]).created_by == MINJI


def test_delete_me_leaves_all_my_rooms(client, full_room, wookyung, minji, junho, storage, auth_admin):
    other = client.post("/rooms", headers=junho).json()
    assert join(client, minji, other).status_code == 200

    response = client.delete("/me", headers=minji)

    assert response.json()["closed_rooms"] == 2
    assert read_room(client, wookyung, full_room)["members"][0]["is_me"] is True
    assert len(read_room(client, junho, other)["members"]) == 1


def test_delete_me_also_removes_my_closure_notes(
    client, busy_room, wookyung, minji, storage, auth_admin, db_sessionmaker
):
    client.post(f"/rooms/{busy_room['id']}/leave", headers=minji)
    assert count(db_sessionmaker, RoomClosure, user_id=WOOKYUNG) == 1

    client.delete("/me", headers=wookyung)

    assert count(db_sessionmaker, RoomClosure) == 0
    assert count(db_sessionmaker, Room) == 0


def test_delete_me_works_for_brand_new_user(client, storage, auth_admin):
    """동의도 안 한 채 지워도 돼요(로그인 계정만 지워요)."""
    response = client.delete("/me", headers=login_as(MINJI))

    assert response.status_code == 200
    assert response.json()["closed_rooms"] == 0
    assert auth_admin.deleted == [MINJI]


def test_auth_failure_is_503_and_retry_finishes(client, full_room, minji, storage, auth_admin, db_sessionmaker):
    auth_admin.fail = True

    response = client.delete("/me", headers=minji)

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "account_delete_failed"
    assert count(db_sessionmaker, Profile, user_id=MINJI) == 0  # 서버 데이터는 이미 지웠어요.

    auth_admin.fail = False
    assert client.delete("/me", headers=minji).status_code == 200
    assert auth_admin.deleted == [MINJI]


def test_delete_me_storage_failure_deletes_nothing(client, busy_room, minji, storage, auth_admin, db_sessionmaker):
    storage.fail_delete = True

    response = client.delete("/me", headers=minji)

    assert response.status_code == 503
    assert count(db_sessionmaker, Profile, user_id=MINJI) == 1
    assert count(db_sessionmaker, Room) == 1
    assert auth_admin.deleted == []


def test_delete_me_without_login_is_401(client):
    assert client.delete("/me").status_code == 401


# --- Apple 로그인 ---


def test_apple_login_token_is_accepted(client):
    """Supabase가 Apple 로그인 사용자에게 준 토큰도 이메일 로그인과 똑같이 받아요."""
    response = client.get("/me", headers=apple_login_as(MINJI))

    assert response.status_code == 200
    assert response.json()["id"] == MINJI
    assert response.json()["email"] == "abc123@privaterelay.appleid.com"


def test_delete_apple_user_revokes_with_code(client, storage, auth_admin, apple):
    response = client.request("DELETE", "/me", headers=apple_login_as(MINJI), json={"apple_authorization_code": "c1a2b3"})

    assert response.json()["apple_revoke"] == "revoked"
    assert apple.codes == ["c1a2b3"]
    assert auth_admin.deleted == [MINJI]


def test_delete_apple_user_without_code_still_deletes(client, storage, auth_admin, apple):
    response = client.delete("/me", headers=apple_login_as(MINJI))

    assert response.status_code == 200
    assert response.json()["apple_revoke"] == "no_code"
    assert apple.codes == []


def test_apple_failure_does_not_block_delete(client, storage, auth_admin, apple):
    apple.succeed = False

    response = client.request("DELETE", "/me", headers=apple_login_as(MINJI), json={"apple_authorization_code": "old"})

    assert response.status_code == 200
    assert response.json()["apple_revoke"] == "failed"
    assert auth_admin.deleted == [MINJI]


def test_apple_not_configured_is_skipped(client, storage, auth_admin):
    from app.account_services import get_apple_revoker
    from app.main import app

    app.dependency_overrides[get_apple_revoker] = lambda: None
    try:
        response = client.request("DELETE", "/me", headers=apple_login_as(MINJI), json={"apple_authorization_code": "c"})
    finally:
        app.dependency_overrides.pop(get_apple_revoker, None)

    assert response.json()["apple_revoke"] == "not_configured"


def test_email_user_code_is_ignored(client, storage, auth_admin, apple):
    response = client.request("DELETE", "/me", headers=login_as(MINJI), json={"apple_authorization_code": "c"})

    assert response.json()["apple_revoke"] == "not_apple_user"
    assert apple.codes == []


def test_apple_client_secret_is_es256_jwt():
    """Apple에 보내는 client_secret 모양(헤더 kid, iss=팀 ID, sub=번들 ID, aud=appleid)."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    from app.account_services import AppleTokenRevoker

    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    revoker = AppleTokenRevoker("com.example.ouryear", "TEAM123456", "KEY1234567", pem.replace("\n", "\\n"))

    secret = revoker.client_secret(now=int(time.time()))

    assert jwt.get_unverified_header(secret)["kid"] == "KEY1234567"
    claims = jwt.decode(
        secret, key.public_key(), algorithms=["ES256"], audience="https://appleid.apple.com"
    )
    assert (claims["iss"], claims["sub"], claims["exp"] - claims["iat"]) == ("TEAM123456", "com.example.ouryear", 300)


def test_candidates_still_listed_for_friend_before_leave(client, busy_room, wookyung):
    """준비물 확인: 나가기 전에는 후보가 있어요."""
    assert candidates(client, wookyung, busy_room)["items"]
