"""방 만들기, 초대 미리보기, 초대 코드로 참여, 방 조회 테스트.

등장인물
- 우경: 방을 만드는 사람
- 민지: 초대받은 친구
- 준호: 꽉 찬 방에 늦게 들어오려는 세 번째 사람

로그인 토큰과 메모리 DB는 test_me.py, conftest.py와 같은 방식이에요.
client, wookyung, minji, junho, room 준비물은 conftest.py에 있어요(test_photos.py도 같이 써요).
"""

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import Settings, get_settings
from app.main import app
from app.models import RoomMember
from app.rooms import INVITE_CODE_ALPHABET, display_invite_code, normalize_invite_code
from tests.helpers import JUNHO, join, onboard
from tests.test_me import MINJI, WOOKYUNG, consent_body, login_as

# --- 방 만들기 ---


def test_create_room_gives_invite_code_and_seats_owner(room):
    assert room["status"] == "awaiting_submission"
    assert room["capacity"] == 2
    assert room["viewer_id"] == WOOKYUNG
    code = room["invite_code"]
    assert len(code) == 9 and code[4] == "-"
    assert all(ch in INVITE_CODE_ALPHABET for ch in code.replace("-", ""))
    [owner] = room["members"]
    assert owner == {
        **owner,
        "user_id": WOOKYUNG,
        "nickname": "우경",
        "seat": 1,
        "is_me": True,
    }


def test_each_room_gets_a_different_code(client, wookyung):
    codes = {client.post("/rooms", headers=wookyung).json()["invite_code"] for _ in range(5)}
    assert len(codes) == 5


def test_create_room_needs_login(client):
    assert client.post("/rooms").status_code == 401


def test_create_room_needs_consent_first(client):
    response = client.post("/rooms", headers=login_as(WOOKYUNG))
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "consent_required"


def test_create_room_needs_nickname_first(client):
    headers = login_as(WOOKYUNG)
    client.post("/me/consents", headers=headers, json=consent_body())
    response = client.post("/rooms", headers=headers)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "profile_required"


# --- 초대 미리보기 (로그인 없이) ---


def test_invite_preview_without_login(client, room):
    response = client.get(f"/invites/{room['invite_code']}")
    assert response.status_code == 200
    assert response.json() == {
        "room_id": room["id"],
        "invite_code": room["invite_code"],
        "owner_nickname": "우경",
        "member_count": 1,
        "capacity": 2,
        "is_full": False,
    }


def test_invite_preview_accepts_lowercase_and_no_hyphen(client, room):
    typed = room["invite_code"].replace("-", "").lower()
    assert client.get(f"/invites/{typed}").json()["room_id"] == room["id"]


@pytest.mark.parametrize("code", ["ZZZZ-ZZZZ", "abc", "K7Q2-MX9P-EXTRA", "O0O0-I1I1"])
def test_invite_preview_unknown_or_malformed_code(client, room, code):
    response = client.get(f"/invites/{code}")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "invite_not_found"


def test_invite_preview_shows_full_room(client, room, minji):
    join(client, minji, room)
    preview = client.get(f"/invites/{room['invite_code']}").json()
    assert preview["member_count"] == 2
    assert preview["is_full"] is True


# --- 초대 코드로 참여 ---


def test_friend_joins_with_invite_code(client, room, minji):
    response = join(client, minji, room)
    assert response.status_code == 200
    body = response.json()
    assert body["viewer_id"] == MINJI
    assert [(m["nickname"], m["seat"], m["is_me"]) for m in body["members"]] == [
        ("우경", 1, False),
        ("민지", 2, True),
    ]


def test_join_accepts_typed_code(client, room, minji):
    typed = " " + room["invite_code"].replace("-", " ").lower() + " "
    assert join(client, minji, room, code=typed).status_code == 200


def test_joining_twice_is_ok_and_keeps_one_seat(client, room, minji, db_sessionmaker):
    join(client, minji, room)
    again = join(client, minji, room)
    assert again.status_code == 200
    with db_sessionmaker() as session:
        rows = session.scalars(select(RoomMember).where(RoomMember.room_id == room["id"])).all()
    assert len(rows) == 2


def test_owner_joining_own_room_is_ok(client, room, wookyung):
    response = join(client, wookyung, room)
    assert response.status_code == 200
    assert len(response.json()["members"]) == 1


def test_third_person_cannot_join_full_room(client, room, minji, junho):
    join(client, minji, room)
    response = join(client, junho, room)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "room_full"


def test_wrong_code_cannot_join(client, room, minji):
    response = join(client, minji, room, code="ZZZZ-ZZZZ")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "invite_not_found"


def test_code_of_another_room_cannot_join(client, room, wookyung, minji):
    other = client.post("/rooms", headers=wookyung).json()
    assert join(client, minji, room, code=other["invite_code"]).status_code == 404


def test_unknown_room_looks_same_as_wrong_code(client, room, minji):
    response = join(client, minji, {"id": str(uuid.uuid4()), "invite_code": room["invite_code"]})
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "invite_not_found"


def test_join_needs_login_and_onboarding(client, room):
    assert client.post(f"/rooms/{room['id']}/join", json={"invite_code": room["invite_code"]}).status_code == 401
    response = join(client, login_as(MINJI), room)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "consent_required"


def test_db_rejects_same_seat_twice(room, minji, junho, db_sessionmaker):
    """동시에 두 명이 들어오는 상황 흉내: 서버 확인을 건너뛰고 2번 자리에 두 번 넣으면 DB가 거절해요."""
    with db_sessionmaker() as session:
        session.add(RoomMember(room_id=room["id"], user_id=MINJI, seat=2))
        session.commit()
        session.add(RoomMember(room_id=room["id"], user_id=JUNHO, seat=2))
        with pytest.raises(IntegrityError):
            session.commit()


# --- 방 조회 ---


def test_both_members_can_read_room(client, room, wookyung, minji):
    join(client, minji, room)
    mine = client.get(f"/rooms/{room['id']}", headers=wookyung).json()
    theirs = client.get(f"/rooms/{room['id']}", headers=minji).json()
    assert mine["viewer_id"] == WOOKYUNG and theirs["viewer_id"] == MINJI
    assert [m["user_id"] for m in mine["members"]] == [m["user_id"] for m in theirs["members"]] == [WOOKYUNG, MINJI]


def test_outsider_cannot_read_room(client, room, junho):
    response = client.get(f"/rooms/{room['id']}", headers=junho)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "not_room_member"


def test_unknown_room(client, wookyung):
    response = client.get(f"/rooms/{uuid.uuid4()}", headers=wookyung)
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "room_not_found"


def test_room_id_must_be_uuid(client, wookyung):
    response = client.get("/rooms/not-a-uuid", headers=wookyung)
    assert response.status_code == 422
    # 입력 검사 오류도 계약의 오류 모양 {"detail": {"code", "message"}}이에요(KAN-39).
    assert response.json()["detail"]["code"] == "validation_error"
    assert response.json()["detail"]["fields"] == ["path.room_id"]


def test_new_room_has_round_job_and_submission_status(client, room, minji):
    """계약의 방 응답 필드: round 1, job_id null, 모두 아직 안 냄(pending)."""
    assert room["round"] == 1
    assert room["job_id"] is None
    joined = join(client, minji, room).json()
    assert [m["submission_status"] for m in joined["members"]] == ["pending", "pending"]


# --- 초대 코드 모양 ---


@pytest.mark.parametrize(
    ("typed", "stored"),
    [
        ("K7Q2-MX9P", "K7Q2MX9P"),
        ("k7q2mx9p", "K7Q2MX9P"),
        (" K7Q2 MX9P ", "K7Q2MX9P"),
        ("K7Q2-MX9", None),
        ("I0L1-MX9P", None),
    ],
)
def test_normalize_invite_code(typed, stored):
    assert normalize_invite_code(typed) == stored


def test_display_invite_code():
    assert display_invite_code("K7Q2MX9P") == "K7Q2-MX9P"


# --- 정원 설정 (ROOM_CAPACITY) ---

GAYOUNG = "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"


def test_capacity_comes_from_settings_and_is_kept_per_room(client, wookyung, minji, junho):
    """정원을 4명으로 바꾸면 새 방부터 4명까지 들어와요. 그 전에 만든 2명 방은 그대로예요."""
    old_room = client.post("/rooms", headers=wookyung).json()
    app.dependency_overrides[get_settings] = lambda: Settings(room_capacity=4)
    try:
        big_room = client.post("/rooms", headers=wookyung).json()
    finally:
        app.dependency_overrides.pop(get_settings, None)
    assert old_room["capacity"] == 2 and big_room["capacity"] == 4

    gayoung = onboard(client, GAYOUNG, "가영")
    for headers in (minji, junho, gayoung):
        assert join(client, headers, big_room).status_code == 200
    seats = [
        (m["nickname"], m["seat"]) for m in client.get(f"/rooms/{big_room['id']}", headers=wookyung).json()["members"]
    ]
    assert seats == [("우경", 1), ("민지", 2), ("준호", 3), ("가영", 4)]
    assert client.get(f"/invites/{big_room['invite_code']}").json()["is_full"] is True
    assert join(client, login_as(GAYOUNG), old_room).status_code == 200
    assert join(client, junho, old_room).status_code == 409


@pytest.mark.parametrize("capacity", [1, 21])
def test_capacity_setting_must_be_sensible(capacity):
    with pytest.raises(ValueError):
        Settings(room_capacity=capacity)


def test_create_room_retries_when_invite_code_is_taken_at_the_same_moment(client, wookyung, monkeypatch):
    # 미리 확인할 때는 비어 있었지만, 저장하는 순간 다른 방이 같은 코드를 가져간 상황이에요.
    # 500 대신 새 코드로 다시 만들어야 해요.
    first = client.post("/rooms", headers=wookyung).json()
    taken = normalize_invite_code(first["invite_code"])
    codes = iter([taken, "ABCDEFGH"])
    monkeypatch.setattr("app.rooms.new_invite_code", lambda: next(codes))
    from sqlalchemy.orm import Session

    real_scalar = Session.scalar
    checks = {"n": 0}

    def scalar_miss_first_check(self, statement, *args, **kwargs):
        if "invite_code" in str(statement) and checks["n"] == 0:
            checks["n"] += 1
            return None  # 미리 확인할 때는 아직 없던 것처럼
        return real_scalar(self, statement, *args, **kwargs)

    monkeypatch.setattr(Session, "scalar", scalar_miss_first_check)
    response = client.post("/rooms", headers=wookyung)

    assert response.status_code == 201
    assert response.json()["invite_code"] == "ABCD-EFGH"


def test_room_list_only_contains_joined_rooms(client, room, wookyung, minji, junho):
    join(client, minji, room)
    other = client.post("/rooms", headers=junho).json()
    assert client.get("/rooms").status_code == 401
    for headers, viewer in ((wookyung, WOOKYUNG), (minji, MINJI)):
        response = client.get("/rooms", headers=headers)
        assert response.status_code == 200
        [item] = response.json()
        assert item["id"] == room["id"]
        assert item["viewer_id"] == viewer
        assert [member["user_id"] for member in item["members"] if member["is_me"]] == [viewer]
    assert [item["id"] for item in client.get("/rooms", headers=junho).json()] == [other["id"]]


def test_room_list_is_empty_before_joining(client, junho):
    response = client.get("/rooms", headers=junho)
    assert response.status_code == 200
    assert response.json() == []
