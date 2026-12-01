"""서버 설정.

값은 환경 변수나 server/.env 파일에서 읽어요. 항목 목록은 .env.example에 있어요.
로그인 토큰 확인은 SUPABASE_URL(필수)과 SUPABASE_JWT_SECRET(예전 방식 프로젝트만)을 써요.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVER_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=SERVER_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "local"

    # 비어 있어도 서버는 켜져요. DB와 Supabase를 쓰는 기능에서 값이 필요해요.
    database_url: SecretStr | None = None
    supabase_url: str | None = None
    # 키는 SecretStr로 감싸서 로그나 오류 메시지에 그대로 찍히지 않게 해요.
    supabase_anon_key: SecretStr | None = None
    supabase_service_role_key: SecretStr | None = None
    # 예전(HS256) 서명 방식 프로젝트에서만 채워요. 새 방식은 비워 두면 공개 키(JWKS)로 확인해요.
    supabase_jwt_secret: SecretStr | None = None

    # 새로 만드는 방의 정원. 첫 베타는 나와 친구 2명이에요. 늘리려면 .env에 ROOM_CAPACITY=4처럼 적어요.
    # 이미 만든 방은 만들 때의 정원(rooms.capacity)을 그대로 써요.
    room_capacity: int = Field(default=2, ge=2, le=20)


@lru_cache
def get_settings() -> Settings:
    return Settings()
