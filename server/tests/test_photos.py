"""사진 올리기, 제출, 분석 작업 테스트(KAN-39).

등장인물과 준비물(client, wookyung, minji, junho, room)은 conftest.py에 있어요.
우경이 방을 만들고 민지가 들어와요. 준호는 방 밖의 사람이에요.
사진은 진짜 사진이 아니라 파일 앞부분만 JPEG 모양인 가짜 바이트예요. 진짜 Storage 대신 메모리 저장소를 써요.
"""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from app import analysis
from app.config import Settings, get_settings
from app.main import app
from app.models import AnalysisConsent, Job, Room
from app.photos import parse_captured_at, sniff_image_type
from app.storage import MemoryPhotoStorage, get_photo_storage
from tests.helpers import join
from tests.test_me import MINJI, WOOKYUNG

FAKE_JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100
FAKE_PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100


@pytest.fixture
def storage():
    memory = MemoryPhotoStorage()
    app.dependency_overrides[get_photo_storage] = lambda: memory
    yield memory
    app.dependency_overrides.pop(get_photo_storage, None)


@pytest.fixture
def photo_limit():
    """사진 수 한도를 바꿔요. 예: photo_limit(2) → 제출 2장, photo_limit(2, upload=3) → 올리기 3장"""

    def set_limit(limit: int, upload: int = 60) -> None:
        app.dependency_overrides[get_settings] = lambda: Settings(
            _env_file=None, photo_limit=limit, photo_upload_limit=upload
        )

    yield set_limit
    app.dependency_overrides.pop(get_settings, None)


@pytest.fixture
def full_room(client, room, minji):
    assert join(client, minji, room).status_code == 200
    return room


def upload(client, headers, room, client_photo_id="IMG_0001", captured_at="2026-12-14T10:20:00+09:00", data=FAKE_JPEG):
    form = {"client_photo_id": client_photo_id}
    if captured_at is not None:
        form["captured_at"] = captured_at
    return client.post(
        f"/rooms/{room['id']}/photos",
        headers=headers,
        data=form,
        files={"file": ("photo.jpg", data, "image/jpeg")},
    )


def upload_many(client, headers, room, times):
    """촬영 시각 목록대로 사진을 올리고 photo_id 목록을 돌려줘요."""
    ids = []
    for index, captured_at in enumerate(times):
        response = upload(client, headers, room, client_photo_id=f"IMG_{index:04d}", captured_at=captured_at)
        assert response.status_code == 201, response.json()
        ids.append(response.json()["photo_id"])
    return ids


def submit(client, headers, room, photo_ids, consent=True):
    body = {"photo_ids": photo_ids}
    if consent is not None:
        body["consent"] = consent
    return client.post(f"/rooms/{room['id']}/submit", headers=headers, json=body)


def statuses(room_response):
    return {m["user_id"]: m["submission_status"] for m in room_response["members"]}


def job_count(db_sessionmaker, room_id):
    with db_sessionmaker() as session:
        return session.scalar(select(func.count()).select_from(Job).where(Job.room_id == room_id))


# --- 사진 올리기 ---


def test_upload_photo_saves_file_in_private_path(client, full_room, wookyung, storage):
    response = upload(client, wookyung, full_room)

    assert response.status_code == 201
    body = response.json()
    assert body["client_photo_id"] == "IMG_0001"
    path = f"{full_room['id']}/{WOOKYUNG}/{body['photo_id']}.jpg"
    assert storage.files[path] == (FAKE_JPEG, "image/jpeg")


def test_same_client_photo_id_returns_first_photo(client, full_room, wookyung, storage):
    """네트워크 오류 뒤 같은 사진을 다시 올려도 새로 만들지 않아요."""
    first = upload(client, wookyung, full_room).json()
    again = upload(client, wookyung, full_room, data=FAKE_PNG)

    assert again.status_code == 200
    assert again.json() == first
    assert len(storage.files) == 1


def test_same_client_photo_id_is_separate_per_person(client, full_room, wookyung, minji, storage):
    mine = upload(client, wookyung, full_room).json()
    theirs = upload(client, minji, full_room).json()
    assert mine["photo_id"] != theirs["photo_id"]


def test_outsider_cannot_upload(client, full_room, junho, storage):
    response = upload(client, junho, full_room)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "not_room_member"
    assert storage.files == {}


def test_upload_to_unknown_room(client, wookyung, storage):
    response = upload(client, wookyung, {"id": str(uuid.uuid4())})
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "room_not_found"


def test_upload_without_login_is_401(client, full_room, storage):
    assert upload(client, {}, full_room).status_code == 401


def test_upload_limit_is_separate_and_generous(client, full_room, wookyung, storage, photo_limit):
    """제출은 2장까지여도 올리기는 3장까지 돼요. 올린 뒤 다른 사진으로 바꿔 골라도 되게요."""
    photo_limit(2, upload=3)
    ids = upload_many(client, wookyung, full_room, ["2026-12-14T10:20:00+09:00"] * 3)

    response = upload(client, wookyung, full_room, client_photo_id="IMG_9999")
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "photo_count_out_of_range"
    assert "3장" in response.json()["detail"]["message"]
    # 이미 올린 사진을 다시 올리는 건 한도와 상관없이 돼요.
    assert upload(client, wookyung, full_room, client_photo_id="IMG_0000").status_code == 200
    # 올린 3장 중 2장만 골라 제출해요.
    assert submit(client, wookyung, full_room, ids[1:]).status_code == 200


def test_default_limits():
    settings = Settings(_env_file=None)
    assert (settings.photo_limit, settings.photo_upload_limit) == (20, 60)


def test_not_an_image_is_rejected(client, full_room, wookyung, storage):
    response = upload(client, wookyung, full_room, data=b"%PDF-1.7 not a photo")
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "unsupported_image"
    assert storage.files == {}


def test_too_large_photo_is_rejected(client, full_room, wookyung, storage):
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, photo_max_bytes=1024)
    try:
        response = upload(client, wookyung, full_room, data=FAKE_JPEG + b"0" * 2000)
    finally:
        app.dependency_overrides.pop(get_settings, None)
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "photo_too_large"


def test_captured_at_is_optional(client, full_room, wookyung, storage):
    assert upload(client, wookyung, full_room, captured_at=None).status_code == 201
    assert upload(client, wookyung, full_room, client_photo_id="IMG_0002", captured_at="").status_code == 201


@pytest.mark.parametrize("captured_at", ["2026-12-14T10:20:00", "어제", "2026-13-40T00:00:00+09:00"])
def test_captured_at_needs_timezone(client, full_room, wookyung, storage, captured_at):
    response = upload(client, wookyung, full_room, captured_at=captured_at)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "validation_error"


def test_missing_file_is_validation_error(client, full_room, wookyung, storage):
    response = client.post(f"/rooms/{full_room['id']}/photos", headers=wookyung, data={"client_photo_id": "IMG_1"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "validation_error"
    assert response.json()["detail"]["fields"] == ["body.file"]


def test_storage_not_configured_is_503(client, full_room, wookyung):
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, supabase_url=None)
    try:
        response = upload(client, wookyung, full_room)
    finally:
        app.dependency_overrides.pop(get_settings, None)
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "storage_not_configured"


# --- 제출 ---


def test_first_submit_marks_me_submitted(client, full_room, wookyung, minji, storage, db_sessionmaker):
    ids = upload_many(client, wookyung, full_room, ["2026-12-14T10:20:00+09:00", "2026-12-14T11:00:00+09:00"])

    response = submit(client, wookyung, full_room, ids)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "awaiting_submission"
    assert body["job_id"] is None
    assert statuses(body) == {WOOKYUNG: "submitted", MINJI: "pending"}
    # 민지 화면에서도 우경은 submitted예요.
    assert statuses(client.get(f"/rooms/{full_room['id']}", headers=minji).json())[WOOKYUNG] == "submitted"
    assert job_count(db_sessionmaker, full_room["id"]) == 0


def test_same_submit_again_returns_same_result(client, full_room, wookyung, storage):
    ids = upload_many(client, wookyung, full_room, ["2026-12-14T10:20:00+09:00", "2026-12-14T11:00:00+09:00"])
    first = submit(client, wookyung, full_room, ids).json()

    again = submit(client, wookyung, full_room, list(reversed(ids)))  # 순서만 다른 같은 목록

    assert again.status_code == 200
    assert again.json() == first


def test_different_submit_after_submit_is_409(client, full_room, wookyung, storage):
    ids = upload_many(client, wookyung, full_room, ["2026-12-14T10:20:00+09:00", "2026-12-14T11:00:00+09:00"])
    submit(client, wookyung, full_room, ids)

    response = submit(client, wookyung, full_room, ids[:1])
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "already_submitted"


def test_upload_after_submit_is_409(client, full_room, wookyung, storage):
    ids = upload_many(client, wookyung, full_room, ["2026-12-14T10:20:00+09:00"])
    submit(client, wookyung, full_room, ids)

    response = upload(client, wookyung, full_room, client_photo_id="IMG_NEW")
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "already_submitted"


def test_outsider_cannot_submit(client, full_room, wookyung, junho, storage):
    ids = upload_many(client, wookyung, full_room, ["2026-12-14T10:20:00+09:00"])
    response = submit(client, junho, full_room, ids)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "not_room_member"


@pytest.mark.parametrize("photo_ids", [[], ["x"] * 3])
def test_photo_count_out_of_range_on_submit(client, full_room, wookyung, storage, photo_limit, photo_ids):
    photo_limit(2)
    response = submit(client, wookyung, full_room, photo_ids)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "photo_count_out_of_range"


def test_cannot_submit_friends_photo(client, full_room, wookyung, minji, storage):
    friends = upload_many(client, minji, full_room, ["2026-12-14T10:20:00+09:00"])
    response = submit(client, wookyung, full_room, friends)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_photo"


def test_cannot_submit_photo_from_other_room(client, full_room, wookyung, storage):
    other_room = client.post("/rooms", headers=wookyung).json()
    other = upload_many(client, wookyung, other_room, ["2026-12-14T10:20:00+09:00"])
    response = submit(client, wookyung, full_room, other)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_photo"


@pytest.mark.parametrize("bad", ["not-a-uuid", "unknown", "duplicate"])
def test_invalid_photo_ids(client, full_room, wookyung, storage, bad):
    ids = upload_many(client, wookyung, full_room, ["2026-12-14T10:20:00+09:00"])
    photo_ids = {"not-a-uuid": ["사진1"], "unknown": [str(uuid.uuid4())], "duplicate": ids * 2}[bad]
    response = submit(client, wookyung, full_room, photo_ids)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_photo"


def test_submit_while_analyzing_is_409(client, full_room, wookyung, storage, db_sessionmaker):
    ids = upload_many(client, wookyung, full_room, ["2026-12-14T10:20:00+09:00"])
    with db_sessionmaker() as session:
        session.get(Room, full_room["id"]).status = "analyzing"
        session.commit()

    response = submit(client, wookyung, full_room, ids)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "invalid_room_state"


def test_submit_before_friend_joins_waits(client, room, wookyung, minji, storage, db_sessionmaker):
    """친구가 들어오기 전에 먼저 내도 돼요. 작업은 친구가 들어와 제출한 뒤에 생겨요."""
    mine = upload_many(client, wookyung, room, ["2026-12-14T10:20:00+09:00"])
    assert submit(client, wookyung, room, mine).json()["status"] == "awaiting_submission"
    assert job_count(db_sessionmaker, room["id"]) == 0

    join(client, minji, room)
    theirs = upload_many(client, minji, room, ["2026-12-14T10:25:00+09:00"])
    assert submit(client, minji, room, theirs).json()["status"] == "analyzing"
    assert job_count(db_sessionmaker, room["id"]) == 1


@pytest.mark.parametrize("consent", [None, False])
def test_submit_needs_analysis_consent(client, full_room, wookyung, storage, db_sessionmaker, consent):
    ids = upload_many(client, wookyung, full_room, ["2026-12-14T10:20:00+09:00"])

    response = submit(client, wookyung, full_room, ids, consent=consent)

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "analysis_consent_required"
    assert statuses(client.get(f"/rooms/{full_room['id']}", headers=wookyung).json())[WOOKYUNG] == "pending"
    with db_sessionmaker() as session:
        assert session.scalar(select(func.count()).select_from(AnalysisConsent)) == 0


def test_submit_records_analysis_consent(client, full_room, wookyung, storage, db_sessionmaker):
    ids = upload_many(client, wookyung, full_room, ["2026-12-14T10:20:00+09:00"])
    submit(client, wookyung, full_room, ids)
    submit(client, wookyung, full_room, ids)  # 같은 제출을 다시 보내도 동의 기록은 한 줄이에요.

    with db_sessionmaker() as session:
        rows = session.scalars(select(AnalysisConsent)).all()
    assert [(row.room_id, row.user_id, row.round) for row in rows] == [(full_room["id"], WOOKYUNG, 1)]
    assert rows[0].agreed_at is not None


# --- 두 사람 제출, 분석 작업 ---


def test_second_submit_creates_one_job_and_fake_analysis_finds_candidate(
    client, full_room, wookyung, minji, storage, db_sessionmaker
):
    """우경 10:20, 민지 10:21(같은 순간) → 작업 하나, 응답은 analyzing, 가짜 분석 뒤 reviewing."""
    mine = upload_many(client, wookyung, full_room, ["2026-12-14T10:20:00+09:00", "2026-07-01T09:00:00+09:00"])
    theirs = upload_many(client, minji, full_room, ["2026-12-14T01:21:00Z"])  # 시간대가 달라도 같은 순간(10:21 KST)
    submit(client, wookyung, full_room, mine)

    response = submit(client, minji, full_room, theirs)

    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "analyzing"  # 응답을 만든 뒤에 분석이 돌아요.
    assert body["job_id"] is not None
    assert statuses(body) == {WOOKYUNG: "submitted", MINJI: "submitted"}
    assert job_count(db_sessionmaker, full_room["id"]) == 1

    job = client.get(f"/jobs/{body['job_id']}", headers=wookyung).json()
    assert job == {
        "job_id": body["job_id"],
        "kind": "linking",
        "status": "succeeded",
        "progress": {"done": 3, "total": 3},
        "error": None,
    }
    after = client.get(f"/rooms/{full_room['id']}", headers=wookyung).json()
    assert after["status"] == "reviewing"
    assert after["job_id"] == body["job_id"]
    assert after["round"] == 1


def test_fake_analysis_without_close_photos_is_no_candidates(client, full_room, wookyung, minji, storage):
    submit(client, wookyung, full_room, upload_many(client, wookyung, full_room, ["2026-12-14T10:20:00+09:00"]))
    submit(client, minji, full_room, upload_many(client, minji, full_room, ["2026-12-14T15:00:00+09:00", None]))

    assert client.get(f"/rooms/{full_room['id']}", headers=wookyung).json()["status"] == "no_candidates"


def test_resubmit_after_analysis_does_not_make_second_job(client, full_room, wookyung, minji, storage, db_sessionmaker):
    mine = upload_many(client, wookyung, full_room, ["2026-12-14T10:20:00+09:00"])
    theirs = upload_many(client, minji, full_room, ["2026-12-14T10:21:00+09:00"])
    submit(client, wookyung, full_room, mine)
    job_id = submit(client, minji, full_room, theirs).json()["job_id"]

    # 두 사람이 네트워크 오류 뒤 같은 제출을 다시 보내도 작업은 그대로 하나예요.
    assert submit(client, minji, full_room, theirs).json()["job_id"] == job_id
    assert submit(client, wookyung, full_room, mine).json()["job_id"] == job_id
    assert job_count(db_sessionmaker, full_room["id"]) == 1


def test_analysis_failure_marks_room_failed(client, full_room, wookyung, minji, storage, monkeypatch):
    def broken(_times):
        raise RuntimeError("모델 서버가 꺼져 있어요")

    monkeypatch.setattr(analysis, "has_fake_candidate", broken)
    submit(client, wookyung, full_room, upload_many(client, wookyung, full_room, ["2026-12-14T10:20:00+09:00"]))
    job_id = submit(
        client, minji, full_room, upload_many(client, minji, full_room, ["2026-12-14T10:21:00+09:00"])
    ).json()["job_id"]

    job = client.get(f"/jobs/{job_id}", headers=minji).json()
    assert job["status"] == "failed"
    assert job["error"] == {"code": "analysis_error", "retryable": True}
    assert client.get(f"/rooms/{full_room['id']}", headers=minji).json()["status"] == "analysis_failed"


# --- 작업 조회 ---


def test_outsider_cannot_read_job(client, full_room, wookyung, minji, junho, storage):
    submit(client, wookyung, full_room, upload_many(client, wookyung, full_room, ["2026-12-14T10:20:00+09:00"]))
    job_id = submit(
        client, minji, full_room, upload_many(client, minji, full_room, ["2026-12-14T10:21:00+09:00"])
    ).json()["job_id"]
    response = client.get(f"/jobs/{job_id}", headers=junho)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "not_room_member"


def test_unknown_job(client, wookyung):
    response = client.get(f"/jobs/{uuid.uuid4()}", headers=wookyung)
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "job_not_found"


# --- 오류 모양 ---


def test_unknown_path_has_contract_error_shape(client):
    response = client.get("/nope")
    assert response.status_code == 404
    assert response.json() == {"detail": {"code": "not_found", "message": "요청한 주소를 찾을 수 없어요."}}


def test_wrong_method_has_contract_error_shape(client):
    response = client.delete("/health")
    assert response.status_code == 405
    assert response.json()["detail"]["code"] == "method_not_allowed"


# --- 작은 함수들 ---


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (FAKE_JPEG, "image/jpeg"),
        (FAKE_PNG, "image/png"),
        (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "image/webp"),
        (b"\x00\x00\x00\x18ftypheic\x00\x00", "image/heic"),
        (b"GIF89a", None),
        (b"", None),
    ],
)
def test_sniff_image_type(data, expected):
    assert sniff_image_type(data) == expected


def test_parse_captured_at_converts_to_utc():
    assert parse_captured_at("2026-12-14T10:20:00+09:00") == datetime(2026, 12, 14, 1, 20, tzinfo=UTC)
    assert parse_captured_at(None) is None


def test_fake_candidate_needs_two_people_within_30_minutes():
    t = datetime(2026, 12, 14, 1, 20, tzinfo=UTC)
    minutes = analysis.FAKE_MATCH_WINDOW
    assert analysis.has_fake_candidate({"a": [t], "b": [t + minutes]}) is True
    assert analysis.has_fake_candidate({"a": [t], "b": [t + minutes * 2]}) is False
    assert analysis.has_fake_candidate({"a": [t, t]}) is False  # 한 사람 사진끼리는 후보가 아니에요.
    assert analysis.has_fake_candidate({"a": [t], "b": []}) is False
