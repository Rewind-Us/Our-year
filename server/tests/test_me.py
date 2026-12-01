"""약관 동의와 닉네임 API 테스트.

진짜 Supabase 없이 돌아가요.
- 로그인: 테스트 안에서 HS256 비밀값으로 토큰을 만들어 서명해요.
- DB: conftest.py가 테스트마다 새 메모리 SQLite DB를 만들어요.
"""

import time

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.auth import TokenVerifier, get_token_verifier
from app.config import Settings
from app.db import _cached_sessionmaker, to_sqlalchemy_url
from app.main import app
from app.me import CURRENT_POLICY_VERSION
from app.models import Consent

ISSUER = "https://fake-project.supabase.co/auth/v1"
SECRET = "fake-legacy-jwt-secret-for-tests-only-0123456789"
WOOKYUNG = "8d0f6b1e-2c3a-4b5d-9e7f-123456789abc"
MINJI = "1b2c3d4e-5f60-4a7b-8c9d-0e1f2a3b4c5d"


def login_as(user_id: str) -> dict[str, str]:
    now = int(time.time())
    claims = {"sub": user_id, "email": "friend@example.com", "aud": "authenticated", "iss": ISSUER, "exp": now + 3600}
    return {"Authorization": f"Bearer {jwt.encode(claims, SECRET, algorithm='HS256')}"}


def consent_body(terms=True, privacy=True, push=None, version=CURRENT_POLICY_VERSION) -> dict:
    items = [
        {"type": "terms", "policy_version": version, "agreed": terms},
        {"type": "privacy", "policy_version": version, "agreed": privacy},
    ]
    if push is not None:
        items.append({"type": "push", "policy_version": version, "agreed": push})
    return {"items": items}


@pytest.fixture
def client():
    app.dependency_overrides[get_token_verifier] = lambda: TokenVerifier(issuer=ISSUER, jwt_secret=SECRET)
    yield TestClient(app)
    app.dependency_overrides.pop(get_token_verifier, None)


@pytest.fixture
def me(client):
    return login_as(WOOKYUNG)


# --- 처음 로그인한 사람 ---


def test_new_user_needs_consent_and_profile(client, me):
    response = client.get("/me", headers=me)

    assert response.status_code == 200
    assert response.json() == {
        "id": WOOKYUNG,
        "email": "friend@example.com",
        "nickname": None,
        "needs_consent": True,
        "needs_profile": True,
        "consents": [],
    }


# --- 동의 ---


def test_consent_then_me_shows_agreed(client, me):
    response = client.post("/me/consents", json=consent_body(push=False), headers=me)

    assert response.status_code == 201
    body = response.json()
    assert body["needs_consent"] is False
    assert {c["type"]: c["agreed"] for c in body["consents"]} == {"terms": True, "privacy": True, "push": False}
    assert client.get("/me", headers=me).json()["needs_consent"] is False


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(consent_body(terms=False), id="이용약관 거절"),
        pytest.param(consent_body(privacy=False), id="개인정보 거절"),
        pytest.param({"items": [{"type": "terms", "policy_version": CURRENT_POLICY_VERSION, "agreed": True}]}, id="개인정보 빠짐"),
    ],
)
def test_required_consent_missing_is_422(client, me, body):
    response = client.post("/me/consents", json=body, headers=me)

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "required_consent_missing"
    assert client.get("/me", headers=me).json()["needs_consent"] is True


def test_old_policy_version_is_422(client, me):
    response = client.post("/me/consents", json=consent_body(version="2025-01"), headers=me)

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "policy_version_outdated"


def test_duplicate_item_is_422(client, me):
    body = consent_body()
    body["items"].append(body["items"][0])

    response = client.post("/me/consents", json=body, headers=me)

    assert response.json()["detail"]["code"] == "duplicate_consent"


def test_unknown_consent_type_is_422(client, me):
    body = consent_body()
    body["items"].append({"type": "marketing", "policy_version": CURRENT_POLICY_VERSION, "agreed": True})

    assert client.post("/me/consents", json=body, headers=me).status_code == 422


def test_push_can_be_turned_off_later_and_history_is_kept(client, me, db_sessionmaker):
    client.post("/me/consents", json=consent_body(push=True), headers=me)
    client.post("/me/consents", json=consent_body(push=False), headers=me)

    consents = {c["type"]: c["agreed"] for c in client.get("/me", headers=me).json()["consents"]}
    assert consents["push"] is False
    with db_sessionmaker() as session:
        # 지우거나 고치지 않고 쌓아요: 3개씩 두 번 = 6줄
        assert session.scalar(select(func.count()).select_from(Consent)) == 6


def test_consent_from_old_policy_version_needs_consent_again(client, me, monkeypatch):
    client.post("/me/consents", json=consent_body(), headers=me)

    # 약관이 새 버전으로 바뀌었다고 가정해요.
    monkeypatch.setattr("app.me.CURRENT_POLICY_VERSION", "2027-01")

    assert client.get("/me", headers=me).json()["needs_consent"] is True


# --- 닉네임 ---


def test_set_nickname(client, me):
    response = client.patch("/me", json={"nickname": "  우경  "}, headers=me)

    assert response.status_code == 200
    assert response.json()["nickname"] == "우경"  # 앞뒤 공백은 지워요.
    assert response.json()["needs_profile"] is False
    assert client.get("/me", headers=me).json()["nickname"] == "우경"


@pytest.mark.parametrize(
    "nickname",
    [
        pytest.param("", id="빈 문자열"),
        pytest.param("   ", id="공백만"),
        pytest.param("가" * 21, id="21자"),
        pytest.param(None, id="null"),
    ],
)
def test_bad_nickname_is_422(client, me, nickname):
    response = client.patch("/me", json={"nickname": nickname}, headers=me)

    assert response.status_code == 422
    assert client.get("/me", headers=me).json()["nickname"] is None


def test_twenty_char_nickname_is_ok(client, me):
    assert client.patch("/me", json={"nickname": "가" * 20}, headers=me).status_code == 200


def test_empty_patch_changes_nothing(client, me):
    client.patch("/me", json={"nickname": "우경"}, headers=me)

    response = client.patch("/me", json={}, headers=me)

    assert response.json()["nickname"] == "우경"


def test_users_do_not_see_each_other(client, me):
    client.patch("/me", json={"nickname": "우경"}, headers=me)
    client.post("/me/consents", json=consent_body(), headers=me)

    minji = client.get("/me", headers=login_as(MINJI)).json()

    assert minji["nickname"] is None
    assert minji["needs_consent"] is True


# --- 로그인과 설정 ---


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [("get", "/me", None), ("patch", "/me", {"nickname": "우경"}), ("post", "/me/consents", consent_body())],
)
def test_without_login_is_401(client, method, path, body):
    response = client.request(method, path, json=body)

    assert response.status_code == 401


def test_without_database_url_is_503(client, me, monkeypatch):
    app.dependency_overrides.clear()  # 테스트 DB를 빼고 진짜 설정을 쓰게 해요.
    app.dependency_overrides[get_token_verifier] = lambda: TokenVerifier(issuer=ISSUER, jwt_secret=SECRET)
    monkeypatch.setattr("app.db.get_settings", lambda: Settings(_env_file=None, database_url=None))
    _cached_sessionmaker.cache_clear()
    try:
        response = client.get("/me", headers=me)
    finally:
        _cached_sessionmaker.cache_clear()

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "db_not_configured"


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("postgresql://u:p@db.example.supabase.co:5432/postgres", "postgresql+psycopg://u:p@db.example.supabase.co:5432/postgres"),
        ("postgres://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("sqlite://", "sqlite://"),
    ],
)
def test_database_url_uses_psycopg(given, expected):
    assert to_sqlalchemy_url(given) == expected


def test_profile_created_by_another_request_at_the_same_time_is_reused(db_sessionmaker, monkeypatch):
    # 다른 요청이 방금 프로필을 만든 상황: 이 요청은 "없음"을 봤지만 만들려는 순간 이미 있어요.
    # 500 대신 이미 있는 프로필을 그대로 써야 해요.
    from app.me import _get_or_create_profile
    from app.models import Profile
    from sqlalchemy.orm import Session

    with db_sessionmaker() as other:
        other.add(Profile(user_id=WOOKYUNG, nickname="우경"))
        other.commit()

    original_get = Session.get
    calls = {"n": 0}

    def get_once_none(self, entity, ident, **kw):
        calls["n"] += 1
        return None if calls["n"] == 1 else original_get(self, entity, ident, **kw)

    monkeypatch.setattr(Session, "get", get_once_none)
    with db_sessionmaker() as session:
        profile = _get_or_create_profile(session, WOOKYUNG)
        session.commit()

    assert profile.nickname == "우경"
    with db_sessionmaker() as check:
        assert check.scalar(select(func.count()).select_from(Profile)) == 1
