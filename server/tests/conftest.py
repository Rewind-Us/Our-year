"""모든 테스트가 같이 쓰는 준비물.

진짜 Supabase DB 대신 메모리 안의 SQLite DB를 테스트마다 새로 만들어요.
테스트가 끝나면 DB도 사라져서, 테스트끼리 데이터가 섞이지 않아요.
"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401  테이블 모델을 Base에 등록해요.
from app.db import Base, get_session
from app.main import app


@pytest.fixture
def db_sessionmaker():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,  # 메모리 DB 하나를 모든 연결이 같이 쓰게 해요.
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, expire_on_commit=False)
    engine.dispose()


@pytest.fixture(autouse=True)
def use_test_db(db_sessionmaker):
    def get_test_session():
        with db_sessionmaker() as session:
            yield session

    app.dependency_overrides[get_session] = get_test_session
    yield
    app.dependency_overrides.pop(get_session, None)
