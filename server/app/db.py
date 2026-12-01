"""DB 연결.

운영에서는 Supabase의 PostgreSQL에 붙어요. 주소는 .env의 DATABASE_URL에서 읽어요.
테스트는 진짜 DB 대신 메모리 안의 SQLite를 써요(tests/conftest.py).

API 함수는 `Depends(get_session)`으로 세션을 받아요. 세션은 "DB와 나누는 대화 한 번"이에요.
요청 하나가 끝나면 세션도 닫혀요.
"""

from collections.abc import Iterator
from functools import lru_cache

from fastapi import HTTPException, status
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """모든 테이블 모델(app/models.py)이 물려받는 바탕 클래스."""


def to_sqlalchemy_url(database_url: str) -> str:
    """Supabase가 주는 postgresql:// 주소를 psycopg(드라이버)용 주소로 바꿔요."""
    for prefix in ("postgresql://", "postgres://"):
        if database_url.startswith(prefix):
            return "postgresql+psycopg://" + database_url.removeprefix(prefix)
    return database_url


@lru_cache
def _cached_sessionmaker() -> sessionmaker[Session]:
    settings = get_settings()
    if settings.database_url is None or not settings.database_url.get_secret_value():
        raise RuntimeError("DATABASE_URL이 비어 있어 DB에 연결할 수 없어요.")
    engine: Engine = create_engine(
        to_sqlalchemy_url(settings.database_url.get_secret_value()),
        pool_pre_ping=True,  # 오래 쉬어 끊긴 연결을 쓰기 전에 확인해요.
    )
    return sessionmaker(bind=engine, expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """API에 DB 세션을 빌려줘요. 설정이 비어 있으면 500 대신 503을 보내요."""
    try:
        make_session = _cached_sessionmaker()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "db_not_configured", "message": str(exc)},
        ) from exc
    with make_session() as session:
        yield session
