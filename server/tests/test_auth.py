"""로그인 토큰 확인 테스트.

실제 Supabase 없이, 테스트 안에서 만든 가짜 키로 토큰을 서명해서 확인해요.
"""

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.auth import (
    AuthError,
    TokenVerifier,
    build_verifier,
    get_token_verifier,
    _cached_verifier,
)
from app.config import Settings
from app.main import app

SUPABASE_URL = "https://fake-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
USER_ID = "8d0f6b1e-2c3a-4b5d-9e7f-123456789abc"
LEGACY_SECRET = "fake-legacy-jwt-secret-for-tests-only-0123456789"

# 테스트에서만 쓰는 ES256 키 한 쌍. Supabase 대신 우리가 토큰을 서명해요.
PRIVATE_KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_PRIVATE_KEY = ec.generate_private_key(ec.SECP256R1())


class FakeKeyProvider:
    """JWKS를 인터넷에서 받는 대신 테스트 공개 키를 바로 돌려줘요."""

    def get_key(self, token: str) -> object:
        return PRIVATE_KEY.public_key()


def make_token(
    *,
    key=PRIVATE_KEY,
    algorithm="ES256",
    expires_in=3600,
    **overrides,
) -> str:
    now = int(time.time())
    claims = {
        "sub": USER_ID,
        "email": "friend@example.com",
        "aud": "authenticated",
        "role": "authenticated",
        "iss": ISSUER,
        "iat": now,
        "exp": now + expires_in,
        "is_anonymous": False,
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key, algorithm=algorithm, headers={"kid": "test-key"})


@pytest.fixture
def verifier() -> TokenVerifier:
    return TokenVerifier(issuer=ISSUER, key_provider=FakeKeyProvider(), jwt_secret=LEGACY_SECRET)


@pytest.fixture
def client(verifier):
    app.dependency_overrides[get_token_verifier] = lambda: verifier
    yield TestClient(app)
    app.dependency_overrides.clear()


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# --- GET /me ---


def test_me_returns_current_user(client):
    response = client.get("/me", headers=auth_header(make_token()))

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == USER_ID
    assert body["email"] == "friend@example.com"


def test_me_without_token_is_401(client):
    response = client.get("/me")

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "unauthorized"
    assert response.headers["www-authenticate"] == "Bearer"


def test_me_with_bad_token_is_401(client):
    response = client.get("/me", headers=auth_header("not-a-jwt"))

    assert response.status_code == 401


def test_me_without_supabase_url_is_503(monkeypatch):
    # 설정이 비어 있으면 서버 오류(500) 대신 설정이 필요하다는 503을 보내요.
    monkeypatch.setattr("app.auth.get_settings", lambda: Settings(_env_file=None, supabase_url=None))
    _cached_verifier.cache_clear()
    try:
        response = TestClient(app).get("/me", headers=auth_header(make_token()))
    finally:
        _cached_verifier.cache_clear()

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "auth_not_configured"


# --- TokenVerifier ---


def test_legacy_hs256_token_is_accepted(verifier):
    token = make_token(key=LEGACY_SECRET, algorithm="HS256")

    assert verifier.verify(token).id == USER_ID


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(make_token(expires_in=-60), id="만료된 토큰"),
        pytest.param(make_token(key=OTHER_PRIVATE_KEY), id="다른 키로 서명"),
        pytest.param(make_token(iss="https://other.supabase.co/auth/v1"), id="다른 프로젝트"),
        pytest.param(make_token(aud="anon"), id="로그인 안 한 공개 키 토큰"),
        pytest.param(make_token(sub=None), id="사용자 ID 없음"),
        pytest.param(make_token(is_anonymous=True), id="익명 사용자"),
        pytest.param(make_token(key="wrong-secret-0123456789-0123456789", algorithm="HS256"), id="틀린 secret"),
    ],
)
def test_invalid_tokens_are_rejected(verifier, token):
    with pytest.raises(AuthError):
        verifier.verify(token)


def test_hs256_rejected_when_secret_not_set():
    # 새 방식 프로젝트(JWT secret 없음)에서는 HS256 토큰을 받지 않아요.
    verifier = TokenVerifier(issuer=ISSUER, key_provider=FakeKeyProvider(), jwt_secret=None)

    with pytest.raises(AuthError):
        verifier.verify(make_token(key=LEGACY_SECRET, algorithm="HS256"))


def test_unsigned_token_is_rejected(verifier):
    token = jwt.encode({"sub": USER_ID, "aud": "authenticated", "iss": ISSUER}, None, algorithm="none")

    with pytest.raises(AuthError):
        verifier.verify(token)


def test_build_verifier_uses_supabase_urls():
    settings = Settings(_env_file=None, supabase_url=SUPABASE_URL + "/")

    verifier = build_verifier(settings)

    assert verifier.issuer == ISSUER
    assert verifier.jwt_secret is None


def test_jwks_key_provider_finds_key_by_kid(monkeypatch):
    # 실제 JwksKeyProvider가 공개 키 목록에서 kid로 키를 고르는지, 인터넷 없이 확인해요.
    public_jwk = jwt.algorithms.ECAlgorithm.to_jwk(PRIVATE_KEY.public_key(), as_dict=True)
    jwks = {"keys": [{**public_jwk, "kid": "test-key", "alg": "ES256", "use": "sig"}]}
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda self: jwks)

    verifier = build_verifier(Settings(_env_file=None, supabase_url=SUPABASE_URL))

    assert verifier.key_provider._client.uri == f"{ISSUER}/.well-known/jwks.json"
    assert verifier.verify(make_token()).email == "friend@example.com"


def test_jwks_connection_failure_is_503_not_401(monkeypatch):
    # 공개 키 서버에 연결이 안 되면 토큰이 잘못된 게 아니므로 401(로그아웃) 대신 503을 보내요.
    def fail(self):
        raise jwt.PyJWKClientConnectionError("connection refused")

    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", fail)
    verifier = build_verifier(Settings(_env_file=None, supabase_url=SUPABASE_URL))
    app.dependency_overrides[get_token_verifier] = lambda: verifier
    try:
        response = TestClient(app).get("/me", headers=auth_header(make_token()))
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "auth_unavailable"
