"""로그인한 사용자 확인.

로그인과 회원가입은 앱이 Supabase Auth로 직접 해요. 앱은 로그인 후 받은
access token(JWT)을 요청 헤더에 붙여 보내요.

    Authorization: Bearer <access token>

서버는 이 토큰이 우리 Supabase 프로젝트가 서명한 것인지, 아직 유효한지
확인한 뒤 토큰 안의 사용자 ID(sub)로 "지금 요청한 사람"을 알아내요.
비밀번호는 서버를 거치지 않아요.

서명 확인 방식은 두 가지예요.
- 새 방식(비대칭 키, ES256/RS256): Supabase가 공개한 공개 키 목록(JWKS)으로 확인해요.
  SUPABASE_URL만 있으면 돼요.
- 예전 방식(HS256): 프로젝트의 JWT secret으로 확인해요. SUPABASE_JWT_SECRET이 있을 때만 써요.
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Protocol

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings, get_settings

# Supabase가 로그인한 사용자 토큰에 넣는 audience 값이에요.
SUPABASE_AUDIENCE = "authenticated"
ASYMMETRIC_ALGORITHMS = ["ES256", "RS256"]
SYMMETRIC_ALGORITHMS = ["HS256"]


@dataclass(frozen=True)
class CurrentUser:
    """토큰에서 꺼낸 현재 사용자 정보."""

    id: str
    email: str | None
    # 로그인 방법(Supabase 토큰의 app_metadata.providers). 예: ("email",), ("apple",). 계정 삭제 때 Apple 연결 끊기에 써요.
    providers: tuple[str, ...] = ()

    @property
    def signed_in_with_apple(self) -> bool:
        return "apple" in self.providers


class AuthError(Exception):
    """토큰을 믿을 수 없을 때 내는 오류. 사용자에게는 401로 바뀌어요."""


class AuthUnavailableError(Exception):
    """Supabase 공개 키 서버에 연결하지 못해 토큰을 확인할 수 없을 때 내는 오류. 503으로 바뀌어요.

    토큰이 잘못된 게 아니라 확인을 못 한 것이라, 401을 보내면 앱이 멀쩡한 사용자를 로그아웃시킬 수 있어요.
    """


class KeyProvider(Protocol):
    def get_key(self, token: str) -> object: ...


class JwksKeyProvider:
    """Supabase 공개 키 목록(JWKS)에서 토큰에 맞는 공개 키를 찾아요. 받아 온 키는 캐시해요."""

    def __init__(self, jwks_url: str):
        self._client = jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=600, timeout=5)

    def get_key(self, token: str) -> object:
        try:
            return self._client.get_signing_key_from_jwt(token).key
        except jwt.PyJWKClientConnectionError as exc:
            # 연결 실패는 토큰 문제가 아니에요. PyJWKClientError보다 먼저 잡아야 해요(하위 클래스라서).
            raise AuthUnavailableError("로그인 서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.") from exc
        except jwt.PyJWKClientError as exc:
            raise AuthError("서명 키를 찾지 못했어요.") from exc


class TokenVerifier:
    """Supabase access token을 확인하고 CurrentUser를 돌려줘요."""

    def __init__(
        self,
        issuer: str,
        key_provider: KeyProvider | None = None,
        jwt_secret: str | None = None,
    ):
        self.issuer = issuer
        self.key_provider = key_provider
        self.jwt_secret = jwt_secret

    def verify(self, token: str) -> CurrentUser:
        try:
            algorithm = jwt.get_unverified_header(token).get("alg")
        except jwt.InvalidTokenError as exc:
            raise AuthError("토큰 형식이 올바르지 않아요.") from exc

        # 토큰 머리글의 alg를 그대로 믿지 않고, 우리가 허용한 방식과 그에 맞는 키만 써요.
        if algorithm in ASYMMETRIC_ALGORITHMS and self.key_provider is not None:
            key, algorithms = self.key_provider.get_key(token), ASYMMETRIC_ALGORITHMS
        elif algorithm in SYMMETRIC_ALGORITHMS and self.jwt_secret:
            key, algorithms = self.jwt_secret, SYMMETRIC_ALGORITHMS
        else:
            raise AuthError("허용하지 않는 서명 방식이에요.")

        try:
            claims = jwt.decode(
                token,
                key=key,
                algorithms=algorithms,
                audience=SUPABASE_AUDIENCE,
                issuer=self.issuer,
                options={"require": ["exp", "sub", "aud", "iss"]},
                leeway=10,
            )
        except jwt.ExpiredSignatureError as exc:
            raise AuthError("토큰이 만료됐어요.") from exc
        except jwt.InvalidTokenError as exc:
            raise AuthError("토큰을 확인하지 못했어요.") from exc

        # 익명 로그인은 쓰지 않아요. 이메일이나 Apple로 로그인한 사용자만 받아요.
        if claims.get("is_anonymous") is True:
            raise AuthError("익명 사용자는 쓸 수 없어요.")

        return CurrentUser(id=claims["sub"], email=claims.get("email"), providers=_providers(claims))


def _providers(claims: dict) -> tuple[str, ...]:
    """Supabase 토큰의 app_metadata에서 로그인 방법을 꺼내요. Apple로 가입하면 provider가 "apple"이에요.

    Apple 로그인 토큰도 이메일 로그인과 같은 프로젝트 키로 서명되고 aud, iss도 같아서 확인 방법은 똑같아요.
    "이메일 가리기"를 고른 사람은 email이 ...@privaterelay.appleid.com이에요.
    """
    meta = claims.get("app_metadata")
    if not isinstance(meta, dict):
        return ()
    found: list[str] = []
    providers = meta.get("providers")
    if isinstance(providers, list):
        found.extend(p for p in providers if isinstance(p, str))
    provider = meta.get("provider")
    if isinstance(provider, str):
        found.append(provider)
    return tuple(dict.fromkeys(found))


def build_verifier(settings: Settings) -> TokenVerifier:
    if not settings.supabase_url:
        raise RuntimeError("SUPABASE_URL이 비어 있어 로그인 토큰을 확인할 수 없어요.")
    base_url = settings.supabase_url.rstrip("/")
    secret = settings.supabase_jwt_secret.get_secret_value() if settings.supabase_jwt_secret else None
    return TokenVerifier(
        issuer=f"{base_url}/auth/v1",
        key_provider=JwksKeyProvider(f"{base_url}/auth/v1/.well-known/jwks.json"),
        jwt_secret=secret,
    )


@lru_cache
def _cached_verifier() -> TokenVerifier:
    return build_verifier(get_settings())


def get_token_verifier() -> TokenVerifier:
    """설정이 비어 있으면 500 대신 '서버 설정이 안 됐다'는 503을 보내요."""
    try:
        return _cached_verifier()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "auth_not_configured", "message": str(exc)},
        ) from exc


# auto_error=False: 헤더가 없을 때도 FastAPI 기본 403 대신 우리가 정한 401을 보내려고 해요.
bearer_scheme = HTTPBearer(auto_error=False, description="Supabase 로그인 후 받은 access token")


def _unauthorized(message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"code": "unauthorized", "message": message},
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    verifier: Annotated[TokenVerifier, Depends(get_token_verifier)],
) -> CurrentUser:
    """로그인이 필요한 API에 붙이는 의존성. 토큰이 없거나 잘못되면 401을 보내요."""
    if credentials is None:
        raise _unauthorized("로그인이 필요해요.")
    try:
        return verifier.verify(credentials.credentials)
    except AuthError as exc:
        raise _unauthorized(str(exc)) from exc
    except AuthUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "auth_unavailable", "message": str(exc)},
        ) from exc
