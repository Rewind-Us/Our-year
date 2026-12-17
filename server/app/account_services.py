"""계정 삭제 때 부르는 바깥 서비스 (KAN-48).

1. Supabase Auth 관리자 API: 로그인 계정(auth.users)을 지워요. 서비스 키(SUPABASE_SERVICE_ROLE_KEY)가 필요해요.
       DELETE {SUPABASE_URL}/auth/v1/admin/users/{사용자 ID}
2. Apple 로그인 연결 끊기(토큰 취소): 애플 심사 기준(5.1.1(v))이에요. Apple로 가입한 사람이 계정을 지우면
   "설정 > Apple 계정 > Apple로 로그인"에서 우리 앱 연결도 끊어야 해요.

   서버는 Apple refresh token을 저장하지 않아요. 대신 앱이 계정 삭제 직전에 Apple 로그인을 한 번 더 해서
   받은 authorizationCode(5분 동안 한 번만 쓸 수 있는 코드)를 DELETE /me에 같이 보내요.

       앱  AppleAuthentication.signInAsync() → authorizationCode
       앱  DELETE /me {"apple_authorization_code": "c1a2..."}
       서버 POST https://appleid.apple.com/auth/token   (코드 → refresh token)
       서버 POST https://appleid.apple.com/auth/revoke  (refresh token 취소 → 연결 끊김)

   두 요청 모두 client_secret이 필요해요. client_secret은 Apple 키(.p8)로 서버가 서명한 짧은 JWT예요.
   설정(APPLE_CLIENT_ID, APPLE_TEAM_ID, APPLE_KEY_ID, APPLE_PRIVATE_KEY)이 비어 있으면 건너뛰고 로그만 남겨요.
   Apple이 응답하지 않아도 계정 삭제는 막지 않아요(결과는 응답의 apple_revoke에 적어요).

테스트는 진짜 서비스 대신 MemoryAuthAdmin, FakeAppleRevoker를 끼워요.
"""

import logging
import time
from functools import lru_cache
from typing import Annotated, Literal, Protocol

import httpx
import jwt
from fastapi import Depends, HTTPException, status

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

APPLE_AUDIENCE = "https://appleid.apple.com"
APPLE_TOKEN_URL = "https://appleid.apple.com/auth/token"
APPLE_REVOKE_URL = "https://appleid.apple.com/auth/revoke"

AppleRevokeResult = Literal["revoked", "not_apple_user", "no_code", "not_configured", "failed"]


class AuthAdminError(Exception):
    """Supabase 로그인 계정을 지우지 못했을 때. 503으로 바뀌어요."""


# --- Supabase 로그인 계정 지우기 ---


class AuthAdmin(Protocol):
    def delete_user(self, user_id: str) -> None: ...


class SupabaseAuthAdmin:
    def __init__(self, supabase_url: str, service_key: str, timeout: float = 10.0):
        self.base_url = f"{supabase_url.rstrip('/')}/auth/v1/admin/users"
        self.headers = {"Authorization": f"Bearer {service_key}", "apikey": service_key}
        self.timeout = timeout

    def delete_user(self, user_id: str) -> None:
        try:
            response = httpx.delete(f"{self.base_url}/{user_id}", headers=self.headers, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise AuthAdminError("로그인 서버에 연결하지 못했어요.") from exc
        # 404는 이미 지워진 계정이에요(다시 시도한 경우). 성공으로 봐요.
        if response.status_code >= 300 and response.status_code != 404:
            raise AuthAdminError(f"로그인 계정을 지우지 못했어요(Auth {response.status_code}).")


class MemoryAuthAdmin:
    """테스트용. 지운 사용자 ID를 모아요."""

    def __init__(self) -> None:
        self.deleted: list[str] = []
        self.fail = False

    def delete_user(self, user_id: str) -> None:
        if self.fail:
            raise AuthAdminError("로그인 계정을 지우지 못했어요(테스트).")
        self.deleted.append(user_id)


@lru_cache
def _cached_auth_admin(supabase_url: str, service_key: str) -> SupabaseAuthAdmin:
    return SupabaseAuthAdmin(supabase_url, service_key)


def get_auth_admin(settings: Annotated[Settings, Depends(get_settings)]) -> AuthAdmin:
    """설정이 비어 있으면 아무것도 지우기 전에 503을 보내요(반쯤 지워진 계정이 생기지 않게)."""
    key = settings.supabase_service_role_key.get_secret_value() if settings.supabase_service_role_key else ""
    if not settings.supabase_url or not key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "account_delete_not_configured",
                "message": "SUPABASE_URL이나 SUPABASE_SERVICE_ROLE_KEY가 비어 있어 계정을 지울 수 없어요.",
            },
        )
    return _cached_auth_admin(settings.supabase_url, key)


# --- Apple 로그인 연결 끊기 ---


class AppleRevoker(Protocol):
    def revoke_with_code(self, authorization_code: str) -> bool: ...


def _pem(raw: str) -> str:
    """.env에 한 줄로 적은 키("-----BEGIN PRIVATE KEY-----\\nMIG...")도 받게 \\n을 줄바꿈으로 바꿔요."""
    return raw.replace("\\n", "\n").strip()


class AppleTokenRevoker:
    def __init__(self, client_id: str, team_id: str, key_id: str, private_key: str, timeout: float = 10.0):
        self.client_id = client_id
        self.team_id = team_id
        self.key_id = key_id
        self.private_key = _pem(private_key)
        self.timeout = timeout

    def client_secret(self, now: int | None = None) -> str:
        """Apple이 요구하는 client_secret(JWT). 5분짜리로 매번 새로 만들어요."""
        issued = int(now if now is not None else time.time())
        claims = {"iss": self.team_id, "iat": issued, "exp": issued + 300, "aud": APPLE_AUDIENCE, "sub": self.client_id}
        return jwt.encode(claims, self.private_key, algorithm="ES256", headers={"kid": self.key_id})

    def revoke_with_code(self, authorization_code: str) -> bool:
        """코드를 refresh token으로 바꾼 뒤 취소해요. 성공하면 True. 실패해도 예외를 내지 않아요."""
        try:
            secret = self.client_secret()
            token_response = httpx.post(
                APPLE_TOKEN_URL,
                data={
                    "client_id": self.client_id,
                    "client_secret": secret,
                    "code": authorization_code,
                    "grant_type": "authorization_code",
                },
                timeout=self.timeout,
            )
            if token_response.status_code >= 300:
                logger.warning("Apple 코드 교환 실패 %s", token_response.status_code)
                return False
            tokens = token_response.json()
            token = tokens.get("refresh_token") or tokens.get("access_token")
            hint = "refresh_token" if tokens.get("refresh_token") else "access_token"
            if not token:
                logger.warning("Apple 코드 교환 응답에 토큰이 없어요")
                return False
            revoke_response = httpx.post(
                APPLE_REVOKE_URL,
                data={"client_id": self.client_id, "client_secret": secret, "token": token, "token_type_hint": hint},
                timeout=self.timeout,
            )
            if revoke_response.status_code >= 300:
                logger.warning("Apple 토큰 취소 실패 %s", revoke_response.status_code)
                return False
            return True
        except (httpx.HTTPError, ValueError, jwt.PyJWTError):
            logger.exception("Apple 로그인 연결을 끊지 못했어요")
            return False


class FakeAppleRevoker:
    """테스트용."""

    def __init__(self, succeed: bool = True) -> None:
        self.codes: list[str] = []
        self.succeed = succeed

    def revoke_with_code(self, authorization_code: str) -> bool:
        self.codes.append(authorization_code)
        return self.succeed


def get_apple_revoker(settings: Annotated[Settings, Depends(get_settings)]) -> AppleRevoker | None:
    """Apple 설정 넷이 다 있으면 revoker, 하나라도 비면 None(건너뛰기)."""
    key = settings.apple_private_key.get_secret_value() if settings.apple_private_key else ""
    if not (settings.apple_client_id and settings.apple_team_id and settings.apple_key_id and key):
        return None
    return AppleTokenRevoker(settings.apple_client_id, settings.apple_team_id, settings.apple_key_id, key)
