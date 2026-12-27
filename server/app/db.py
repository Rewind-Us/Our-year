"""DB 연결.

운영에서는 Supabase의 PostgreSQL에 붙어요. 주소는 .env의 DATABASE_URL에서 읽어요.
테스트는 진짜 DB 대신 메모리 안의 SQLite를 써요(tests/conftest.py).

API 함수는 `Depends(get_session)`으로 세션을 받아요. 세션은 "DB와 나누는 대화 한 번"이에요.
요청 하나가 끝나면 세션도 닫혀요.
응답을 보낸 뒤 도는 일(ANALYSIS_RUNNER=inline일 때의 분석)은 요청 세션이 이미 닫혀 있어서 `Depends(get_sessionmaker)`로
세션을 만드는 함수를 받아 새 세션을 열어요. 테스트는 get_sessionmaker만 바꿔 끼우면 둘 다 테스트 DB를 써요.
"""

from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException, status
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
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        hide_parameters=True,  # DB 오류 로그에 저장하던 값(캡처 글자, 닉네임 등)이 찍히지 않게 해요(KAN-128).
    )
    return sessionmaker(bind=engine, expire_on_commit=False)


def get_sessionmaker() -> sessionmaker[Session]:
    """세션을 만드는 함수를 돌려줘요. 설정이 비어 있으면 500 대신 503을 보내요."""
    try:
        return _cached_sessionmaker()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "db_not_configured", "message": str(exc)},
        ) from exc


def get_session(make_session: Annotated[sessionmaker[Session], Depends(get_sessionmaker)]) -> Iterator[Session]:
    """API에 DB 세션을 빌려줘요."""
    with make_session() as session:
        yield session
