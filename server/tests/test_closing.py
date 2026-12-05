"""방 나가기와 계정 삭제 테스트(KAN-48).

규칙: 2명 방은 누구든(방장이든 친구든) 나가거나 계정을 지우면 방과 두 사람 사진(Storage 포함)이 모두 지워지고,
남은 사람에게 푸시는 보내지 않고(12/5 우경 결정), 그 방을 열면 410 room_closed로 조용히 알게 돼요.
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
from tests.test_candidates import analyzed, candidates, share_all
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


# --- 방 나가기 ---


@pytest.mark.parametrize("leaver", ["wookyung", "minji"])
def test_anyone_leaving_deletes_room_and_all_photos(request, client, busy_room, storage, db_sessionmaker, leaver):
    """방장(우경)이든 친구(민지)든 나가면 방 전체가 지워져요."""
    headers = request.getfixturevalue(leaver)

    response = client.post(f"/rooms/{busy_room['id']}/leave", headers=headers)

    assert response.status_code == 200
    assert response.json() == {"room_id": busy_room["id"], "closed": True}
    assert storage.files == {}  # 두 사람 사진 파일 모두
    for model in (Room, RoomMember, Photo, Submission, AnalysisConsent, Job, Candidate, CandidateResponse):
        assert count(db_sessionmaker, model) == 0, model.__tablename__


def test_friend_sees_room_closed_after_leave(client, busy_room, wookyung, minji):
    client.post(f"/rooms/{busy_room['id']}/leave", headers=minji)

    response = client.get(f"/rooms/{busy_room['id']}", headers=wookyung)

    assert response.status_code == 410
    assert response.json()["detail"]["code"] == "room_closed"
    assert response.json()["detail"]["message"] == "이 방은 더 이상 볼 수 없어요."
    assert response.json()["detail"]["reason"] == "left"
    # 사진, 후보 API도 같은 답이에요.
    assert client.get(f"/rooms/{busy_room['id']}/candidates", headers=wookyung).status_code == 410
    # 나간 사람에게는 그냥 없는 방이에요.
    assert client.get(f"/rooms/{busy_room['id']}", headers=minji).json()["detail"]["code"] == "room_not_found"


def test_leave_sends_no_push(client, full_room, wookyung, minji, storage, push_sender):
    """사이가 틀어져 떠났을 수도 있어서 남은 사람에게 푸시를 보내지 않아요(12/5 우경 결정)."""
    register_phone(client, wookyung, WOOKYUNG_PHONE)
    register_phone(client, minji, MINJI_PHONE)

    assert client.post(f"/rooms/{full_room['id']}/leave", headers=minji).status_code == 200

    assert push_sender.sent == []


def test_owner_alone_can_leave_before_friend_joins(client, room, wookyung, db_sessionmaker, push_sender, storage):
    response = client.post(f"/rooms/{room['id']}/leave", headers=wookyung)

    assert response.status_code == 200
    assert count(db_sessionmaker, Room) == 0
    assert count(db_sessionmaker, RoomClosure) == 0
    assert push_sender.sent == []
    # 초대 링크도 더는 안 열려요.
    assert client.get(f"/invites/{room['invite_code']}").status_code == 404


def test_outsider_cannot_leave(client, full_room, junho, storage):
    response = client.post(f"/rooms/{full_room['id']}/leave", headers=junho)

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "not_room_member"


def test_leave_twice_is_404(client, full_room, minji, storage):
    assert client.post(f"/rooms/{full_room['id']}/leave", headers=minji).status_code == 200

    response = client.post(f"/rooms/{full_room['id']}/leave", headers=minji)

    assert response.status_code == 404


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

    assert client.get(f"/rooms/{other['id']}", headers=wookyung).status_code == 200


# --- 계정 삭제 ---


def test_delete_me_removes_everything(
    client, busy_room, wookyung, minji, storage, auth_admin, db_sessionmaker, push_sender
):
    register_phone(client, wookyung, WOOKYUNG_PHONE)
    register_phone(client, minji, MINJI_PHONE)

    response = client.delete("/me", headers=minji)

    assert response.status_code == 200
    assert response.json() == {"deleted": True, "closed_rooms": 1, "apple_revoke": "not_apple_user"}
    assert storage.files == {}
    assert count(db_sessionmaker, Room) == 0
    for model in (Profile, Consent, PushToken):
        assert count(db_sessionmaker, model, user_id=MINJI) == 0, model.__tablename__
    assert auth_admin.deleted == [MINJI]
    # 우경은 그대로고, 푸시 없이 방을 열 때 닫힌 걸 알아요.
    assert count(db_sessionmaker, Profile, user_id=WOOKYUNG) == 1
    assert push_sender.sent == []
    detail = client.get(f"/rooms/{busy_room['id']}", headers=wookyung).json()["detail"]
    assert (detail["code"], detail["reason"]) == ("room_closed", "account_deleted")


def test_owner_deleting_account_closes_friend_room_too(client, busy_room, wookyung, minji, storage, auth_admin):
    """예전에는 방장 계정이 지워질 때만 DB cascade로 방이 지워졌어요. 이제 누구든 같은 규칙이에요."""
    assert client.delete("/me", headers=wookyung).status_code == 200

    assert client.get(f"/rooms/{busy_room['id']}", headers=minji).status_code == 410


def test_delete_me_closes_all_my_rooms(client, full_room, wookyung, minji, junho, storage, auth_admin):
    other = client.post("/rooms", headers=junho).json()
    assert join(client, minji, other).status_code == 200

    response = client.delete("/me", headers=minji)

    assert response.json()["closed_rooms"] == 2
    assert client.get(f"/rooms/{full_room['id']}", headers=wookyung).status_code == 410
    assert client.get(f"/rooms/{other['id']}", headers=junho).status_code == 410


def test_delete_me_also_removes_my_closure_notes(
    client, full_room, wookyung, minji, storage, auth_admin, db_sessionmaker
):
    client.post(f"/rooms/{full_room['id']}/leave", headers=minji)
    assert count(db_sessionmaker, RoomClosure, user_id=WOOKYUNG) == 1

    client.delete("/me", headers=wookyung)

    assert count(db_sessionmaker, RoomClosure) == 0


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
