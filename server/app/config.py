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

    # 한 사람이 한 방에 제출할 수 있는 사진 수 한도. 첫 베타 설계는 10~20장이에요.
    photo_limit: int = Field(default=20, ge=1, le=500)
    # 한 사람이 한 방에 올릴 수 있는 사진 수 한도. 제출 한도보다 넉넉해서, 올린 뒤 다른 사진으로 바꿔 골라도 돼요.
    photo_upload_limit: int = Field(default=60, ge=1, le=2000)
    # 사진 한 장(축소본)의 최대 크기. 앱이 줄여서 보내니 넉넉히 5MB예요.
    photo_max_bytes: int = Field(default=5 * 1024 * 1024, ge=1024)
    # 사진을 넣는 Supabase Storage 버킷 이름. 비공개(private) 버킷이어야 해요(migrations/0003).
    photo_bucket: str = "photos"

    # 분석 작업이 이 시간(초) 넘게 끝나지 않으면 멈춘 것으로 보고 실패로 바꿔요. 기본 10분.
    # 서버가 분석 도중 재시작되면 작업이 영원히 "분석 중"으로 남는 걸 막아요(app/analysis.py expire_stale_analysis).
    analysis_timeout_seconds: int = Field(default=600, ge=30, le=86400)


@lru_cache
def get_settings() -> Settings:
    return Settings()
