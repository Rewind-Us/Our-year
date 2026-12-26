"""사진을 저장소로 보내는 동안 DB 연결을 잡고 있지 않은지 확인해요(KAN-146).

연결을 놓은 사이에 방 나가기, 제출, 같은 사진 올리기가 끼어들 수 있어요. 저장소가 파일을 받는 순간에
during_upload로 그 일을 끼워 넣고, 기록 직전에 다시 확인하는지와 파일이 남지 않는지 봐요.
"""

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import QueuePool

from app.db import Base, get_sessionmaker
from app.main import app
from app.models import Photo
from app.storage import MemoryPhotoStorage, StorageError, get_photo_storage
from tests.helpers import join, onboard
from tests.test_me import WOOKYUNG
from tests.test_person_mask import photo as real_photo
from tests.test_person_mask import png as mask_png
from tests.test_person_mask import upload_with_mask
from tests.test_photos import photo_limit, submit, upload  # noqa: F401  photo_limit은 준비물(fixture)이에요.


class BusyStorage(MemoryPhotoStorage):
    """파일을 받은 직후 during_upload를 한 번 불러요. 업로드가 끝나기 전에 다른 요청이 끼어드는 상황이에요."""

    def __init__(self) -> None:
        super().__init__()
        self.during_upload = None

    def upload(self, path, data, content_type):
        super().upload(path, data, content_type)
        hook, self.during_upload = self.during_upload, None
        if hook is not None:
            hook()


@pytest.fixture
def busy_storage():
    storage = BusyStorage()
    app.dependency_overrides[get_photo_storage] = lambda: storage
    yield storage
    app.dependency_overrides.pop(get_photo_storage, None)


def photo_count(make_session) -> int:
    with make_session() as session:
        return session.scalar(select(func.count()).select_from(Photo))


def test_no_db_connection_is_held_while_sending_to_storage(client, busy_storage, tmp_path):
    """연결이 딱 1개인 DB에서도, 사진을 보내는 동안 다른 요청이 DB를 쓸 수 있어요."""
    engine = create_engine(
        f"sqlite:///{tmp_path / 'pool.db'}",
        connect_args={"check_same_thread": False},
        poolclass=QueuePool,
        pool_size=1,
        max_overflow=0,
        pool_timeout=0.2,
    )
    Base.metadata.create_all(engine)
    app.dependency_overrides[get_sessionmaker] = lambda: sessionmaker(bind=engine, expire_on_commit=False)
    wookyung = onboard(client, WOOKYUNG, "우경")
    room = client.post("/rooms", headers=wookyung).json()
    seen = {}

    def read_room_meanwhile():
        seen["connections"] = engine.pool.checkedout()
        seen["status"] = client.get(f"/rooms/{room['id']}", headers=wookyung).status_code

    busy_storage.during_upload = read_room_meanwhile
    try:
        response = upload(client, wookyung, room)
    finally:
        engine.dispose()

    assert seen == {"connections": 0, "status": 200}
    assert response.status_code == 201


def test_leaving_while_uploading_keeps_nothing(client, full_room, wookyung, busy_storage, db_sessionmaker):
    busy_storage.during_upload = lambda: client.post(f"/rooms/{full_room['id']}/leave", headers=wookyung)

    response = upload_with_mask(client, wookyung, full_room, real_photo(), mask_png((320, 240)))

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "not_room_member"
    assert photo_count(db_sessionmaker) == 0
    assert busy_storage.files == {}  # 사진과 마스크 모두 지워요.


def test_account_deletion_while_uploading_keeps_nothing(
    client, room, wookyung, busy_storage, db_sessionmaker, auth_admin, apple
):
    """혼자 있던 방이면 방까지 없어져요."""
    busy_storage.during_upload = lambda: client.delete("/me", headers=wookyung)

    response = upload(client, wookyung, room)

    assert response.status_code == 404
    assert photo_count(db_sessionmaker) == 0
    assert busy_storage.files == {}


def test_submitting_while_uploading_rejects_late_photo(client, full_room, wookyung, busy_storage, db_sessionmaker):
    first = upload(client, wookyung, full_room, "IMG_0001").json()["photo_id"]
    busy_storage.during_upload = lambda: submit(client, wookyung, full_room, [first])

    response = upload(client, wookyung, full_room, "IMG_0002")

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "already_submitted"
    assert photo_count(db_sessionmaker) == 1
    assert len(busy_storage.files) == 1


def test_limit_is_checked_again_before_saving(
    client, full_room, wookyung, busy_storage, db_sessionmaker, photo_limit  # noqa: F811
):
    photo_limit(1, upload=1)
    busy_storage.during_upload = lambda: upload(client, wookyung, full_room, "IMG_0001")

    response = upload(client, wookyung, full_room, "IMG_0002")

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "photo_count_out_of_range"
    assert photo_count(db_sessionmaker) == 1
    assert len(busy_storage.files) == 1


def test_same_photo_uploaded_meanwhile_returns_first(client, full_room, wookyung, busy_storage, db_sessionmaker):
    first = {}
    busy_storage.during_upload = lambda: first.update(upload(client, wookyung, full_room, "IMG_0001").json())

    response = upload(client, wookyung, full_room, "IMG_0001")

    assert response.status_code == 200
    assert response.json() == first
    assert photo_count(db_sessionmaker) == 1
    assert len(busy_storage.files) == 1


def test_db_failure_before_commit_removes_files(client, full_room, wookyung, busy_storage, db_sessionmaker, monkeypatch):
    """기록할 때 DB 연결을 못 얻으면 503이고 파일은 남지 않아요."""

    def break_db():
        def fail(*args, **kwargs):
            raise OperationalError("select 1", {}, Exception("연결 끊김"))

        monkeypatch.setattr(Session, "get", fail)

    busy_storage.during_upload = break_db

    response = upload(client, wookyung, full_room)

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "server_busy"
    assert photo_count(db_sessionmaker) == 0
    assert busy_storage.files == {}


@pytest.mark.parametrize("saved", [False, True])
def test_commit_error_keeps_file_only_if_photo_was_saved(
    client, full_room, wookyung, busy_storage, db_sessionmaker, monkeypatch, saved
):
    """커밋 답을 못 받으면 저장됐는지 다시 확인해요. 저장된 사진의 파일을 지우면 분석이 실패해요."""
    commit = Session.commit

    def break_commit():
        def fail(self):
            if saved:
                commit(self)
            raise OperationalError("commit", {}, Exception("연결 끊김"))

        monkeypatch.setattr(Session, "commit", fail)

    busy_storage.during_upload = break_commit

    response = upload(client, wookyung, full_room)

    assert response.status_code == 503
    assert photo_count(db_sessionmaker) == (1 if saved else 0)
    assert len(busy_storage.files) == (1 if saved else 0)


def test_storage_timeout_after_file_arrived_removes_it(client, full_room, wookyung, busy_storage, db_sessionmaker):
    """저장소가 파일을 받았는데 답만 늦은 경우에도 파일을 남기지 않아요."""

    def time_out():
        raise StorageError("사진 저장소에 연결하지 못했어요.")

    busy_storage.during_upload = time_out

    response = upload(client, wookyung, full_room)

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "storage_unavailable"
    assert photo_count(db_sessionmaker) == 0
    assert busy_storage.files == {}


def test_leaving_and_returning_while_uploading_saves_photo(client, full_room, wookyung, busy_storage, db_sessionmaker):
    """업로드 도중 나갔다가 다시 들어오면 그대로 올라가요."""

    def leave_and_return():
        assert client.post(f"/rooms/{full_room['id']}/leave", headers=wookyung).status_code == 200
        assert join(client, wookyung, full_room).status_code == 200

    busy_storage.during_upload = leave_and_return

    assert upload(client, wookyung, full_room).status_code == 201
    assert photo_count(db_sessionmaker) == 1
    assert len(busy_storage.files) == 1
