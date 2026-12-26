"""모든 테스트가 같이 쓰는 준비물.

진짜 Supabase DB 대신 메모리 안의 SQLite DB를 테스트마다 새로 만들어요.
테스트가 끝나면 DB도 사라져서, 테스트끼리 데이터가 섞이지 않아요.
"""

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ["SENTRY_DSN"] = ""  # .env에 있어도 테스트 오류가 Sentry로 나가지 않게 앱을 부르기 전에 꺼요(KAN-86).

from app import models  # noqa: F401  테이블 모델을 Base에 등록해요.
from app.account_services import FakeAppleRevoker, MemoryAuthAdmin, get_apple_revoker, get_auth_admin
from app.auth import TokenVerifier, get_token_verifier
from app.config import get_settings
from app.db import Base, get_sessionmaker
from app.main import app
from app.push import MemoryPushSender, set_push_sender
from app.storage import MemoryPhotoStorage, get_photo_storage
from tests.helpers import JUNHO, join, onboard
from tests.test_me import ISSUER, MINJI, SECRET, WOOKYUNG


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
def analyze_inline(monkeypatch):
    """흐름 테스트는 워커 없이 API 서버가 응답 뒤 바로 분석하게 해요(ANALYSIS_RUNNER=inline, .env 값과 상관없이).

    워커로 처리하는 흐름은 tests/test_worker.py가 ANALYSIS_RUNNER=worker로 따로 확인해요.
    """
    monkeypatch.setenv("ANALYSIS_RUNNER", "inline")
    monkeypatch.setenv("LINKING_ENGINE", "fake")  # .env가 model이어도 테스트는 모델 없이 돌아요(KAN-44).
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def use_test_db(db_sessionmaker):
    # get_session과 응답 뒤에 도는 가짜 분석이 모두 이 테스트 DB를 써요.
    app.dependency_overrides[get_sessionmaker] = lambda: db_sessionmaker
    yield
    app.dependency_overrides.pop(get_sessionmaker, None)


# --- 방 테스트 준비물 (test_rooms.py, test_photos.py, test_candidates.py) ---
# 우경이 방을 만들고 민지가 들어와요. 준호는 방 밖의 사람이에요. test_me.py는 자기 client를 따로 써요.


@pytest.fixture
def client():
    app.dependency_overrides[get_token_verifier] = lambda: TokenVerifier(issuer=ISSUER, jwt_secret=SECRET)
    yield TestClient(app)
    app.dependency_overrides.pop(get_token_verifier, None)


@pytest.fixture
def wookyung(client):
    return onboard(client, WOOKYUNG, "우경")


@pytest.fixture
def minji(client):
    return onboard(client, MINJI, "민지")


@pytest.fixture
def junho(client):
    return onboard(client, JUNHO, "준호")


@pytest.fixture
def room(client, wookyung):
    response = client.post("/rooms", headers=wookyung)
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def full_room(client, room, minji):
    """우경의 방에 민지까지 들어와 꽉 찬 방."""
    assert join(client, minji, room).status_code == 200
    return room


# --- 사진 저장소 (test_photos.py, test_candidates.py) ---


@pytest.fixture
def storage():
    """진짜 Supabase Storage 대신 메모리 저장소를 써요."""
    memory = MemoryPhotoStorage()
    app.dependency_overrides[get_photo_storage] = lambda: memory
    yield memory
    app.dependency_overrides.pop(get_photo_storage, None)


# --- 푸시 알림, 계정 삭제용 바깥 서비스 (KAN-48, test_push.py, test_closing.py) ---


@pytest.fixture(autouse=True)
def push_sender():
    """진짜 Expo 대신 보낸 알림을 모아 두는 가짜를 써요. 모든 테스트에 끼워서 실수로 바깥에 보내지 않게 해요."""
    sender = MemoryPushSender()
    set_push_sender(sender)
    yield sender
    set_push_sender(None)


@pytest.fixture
def auth_admin():
    """Supabase 로그인 계정 지우기 대신 지운 ID만 모아요."""
    admin = MemoryAuthAdmin()
    app.dependency_overrides[get_auth_admin] = lambda: admin
    yield admin
    app.dependency_overrides.pop(get_auth_admin, None)


@pytest.fixture
def apple():
    """Apple 연결 끊기 대신 받은 코드만 모아요."""
    revoker = FakeAppleRevoker()
    app.dependency_overrides[get_apple_revoker] = lambda: revoker
    yield revoker
    app.dependency_overrides.pop(get_apple_revoker, None)
