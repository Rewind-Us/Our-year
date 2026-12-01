"""서버 설정.

값은 환경 변수나 server/.env 파일에서 읽어요. 항목 목록은 .env.example에 있어요.
Supabase 실제 연결은 다음 PR에서 하고, 지금은 값을 읽어 두는 자리만 만들어요.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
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


@lru_cache
def get_settings() -> Settings:
    return Settings()
