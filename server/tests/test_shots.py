"""캡처 한 장의 저장, 조회, 사용자 수정과 재시도 흐름."""

from datetime import datetime
from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image
from sqlalchemy import select

from app.config import get_settings
from app.models import SHOT_JOB_KIND, Job, Shot
from app.storage import StorageError
from tests.helpers import FAKE_JPEG, FAKE_PNG, jpeg_segment
from tests.test_me import WOOKYUNG, login_as

pytestmark = pytest.mark.usefixtures("storage")


@pytest.fixture(autouse=True)
def leave_queued(monkeypatch):
    # KAN-57 API 테스트에서는 결과를 직접 만들어 응답 표현을 확인해요.
    monkeypatch.setenv("ANALYSIS_RUNNER", "worker")
    monkeypatch.setenv("SHOT_HIDE_THRESHOLD", "0.38")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()



def upload(client, headers, key="shot-a", image=FAKE_PNG, **fields):
    return client.post(
        "/shots",
        headers=headers,
        data={"client_shot_id": key, "consent": "true", **fields},
        files={"file": ("capture.png", image, "image/png")},
    )


@pytest.fixture
def shot_id(client, wookyung):
    response = upload(client, wookyung)
    assert response.status_code == 201
    return response.json()["shot_id"]


def analyze(db_sessionmaker, shot_id, *, target=None, activity=None, p_skip=0.1):
    with db_sessionmaker.begin() as session:
        active = session.scalar(select(Job).where(Job.shot_id == shot_id, Job.status == "queued"))
        if active is not None:
            active.status = "succeeded"
        session.get(Shot, shot_id).apply_analysis_result(
            target=target,
            activity=activity,
            action_type="VISIT",
            category_id="food",
            category_version=1,
            p_skip=p_skip,
        )


def test_upload_strips_metadata_and_leaves_shot_queued(client, wookyung, storage, db_sessionmaker):
    exif = jpeg_segment(0xE1, b"Exif\x00\x00synthetic-metadata")
    image = FAKE_JPEG[:2] + exif + FAKE_JPEG[2:]
    response = upload(client, wookyung, image=image, captured_at="2026-04-12T21:03:00+09:00")
    assert response.status_code == 201
    item = response.json()
    assert item["status"] == "queued"
    assert item["saved_at"] == "2026-04-12T12:03:00Z"
    assert item["display_title"] is None
    assert item["error_code"] is None
    assert item["hidden"] is False
    assert "storage_path" not in item

    [(path, (data, content_type))] = storage.files.items()
    assert path == f"shots/{WOOKYUNG}/{item['shot_id']}.jpg"
    assert exif not in data
    assert content_type == "image/jpeg"
    preview = client.get(item["preview_url"], headers=wookyung)
    assert preview.status_code == 200
    assert preview.content == data
    assert preview.headers["content-type"] == "image/jpeg"
    assert preview.headers["cache-control"] == "private, no-store"
    with db_sessionmaker() as session:
        job = session.scalars(select(Job)).one()
        assert (job.kind, job.shot_id, job.status) == (SHOT_JOB_KIND, item["shot_id"], "queued")


def test_upload_uses_capture_resolution_for_ocr(client, wookyung, storage, monkeypatch):
    monkeypatch.setenv("PHOTO_MAX_EDGE", "1280")
    monkeypatch.delenv("SHOT_MAX_EDGE", raising=False)
    get_settings.cache_clear()

    with BytesIO() as out, Image.new("RGB", (3600, 1800), "white") as image:
        image.save(out, "PNG")
        response = upload(client, wookyung, image=out.getvalue())
    assert response.status_code == 201
    [(saved, _)] = storage.files.values()
    with Image.open(BytesIO(saved)) as image:
        assert image.size == (3000, 1500)


def test_upload_keeps_iphone_screenshot_size(client, wookyung, storage, monkeypatch):
    # 아이폰 캡처는 서버가 다시 줄이거나 압축하지 않아요(KAN-120, 업로드 속도).
    monkeypatch.delenv("SHOT_MAX_EDGE", raising=False)
    get_settings.cache_clear()

    with BytesIO() as out, Image.new("RGB", (1206, 2622), "white") as image:
        image.save(out, "PNG")
        response = upload(client, wookyung, image=out.getvalue())
    assert response.status_code == 201
    [(saved, _)] = storage.files.values()
    with Image.open(BytesIO(saved)) as image:
        assert image.size == (1206, 2622)


def test_upload_is_idempotent_per_owner_at_limit(client, wookyung, minji, storage, monkeypatch):
    monkeypatch.setenv("SHOT_UPLOAD_LIMIT", "1")
    get_settings.cache_clear()
    accepted = upload(client, wookyung)
    assert accepted.status_code == 201
    first = accepted.json()
    shot_id = first["shot_id"]
    assert datetime.fromisoformat(first["saved_at"]) <= datetime.fromisoformat(first["created_at"])

    rejected = upload(client, wookyung, key="new-shot")
    assert rejected.status_code == 422
    assert rejected.json()["detail"]["code"] == "shot_count_out_of_range"
    assert len(storage.files) == 1
    assert [item["shot_id"] for item in client.get("/shots", headers=wookyung).json()["items"]] == [shot_id]

    # 한도에 도달해도 대체 파일과 시각은 무시하고 기존 캡처를 돌려줘요.
    duplicate = upload(client, wookyung, image=b"other file", captured_at="다른 시각")
    assert duplicate.status_code == 200
    assert duplicate.json() == first
    assert len(storage.files) == 1

    edited = client.patch(f"/shots/{shot_id}", headers=wookyung, json={"decision": "past"}).json()
    assert upload(client, wookyung).json() == edited
    assert len(storage.files) == 1

    other = upload(client, minji)
    assert other.status_code == 201
    assert other.json()["shot_id"] != shot_id
    assert len(storage.files) == 2


def test_upload_requires_agreement(client, wookyung, storage):
    declined = upload(client, wookyung, consent="false")
    assert declined.status_code == 403
    assert declined.json()["detail"]["code"] == "consent_required"
    new_user = login_as(str(uuid4()))
    response = upload(client, new_user)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "consent_required"
    assert not storage.files


def test_storage_failure_leaves_upload_retryable(client, wookyung, storage, monkeypatch):
    put = storage.upload

    def fail_after_write(*args):
        put(*args)
        raise StorageError("가상 저장 오류")

    with monkeypatch.context() as patch:
        patch.setattr(storage, "upload", fail_after_write)
        response = upload(client, wookyung)
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "storage_unavailable"
    assert not storage.files
    assert client.get("/shots", headers=wookyung).json()["items"] == []
    assert upload(client, wookyung).status_code == 201


@pytest.mark.parametrize(
    ("method", "suffix", "body"),
    [
        ("GET", "", None),
        ("GET", "/preview", None),
        ("PATCH", "", {"user_title": "수정 시도"}),
        ("PATCH", "", {"user_restored": True}),
        ("POST", "/analysis/retry", None),
    ],
)
def test_other_users_and_missing_shots_return_404(client, minji, shot_id, method, suffix, body):
    response = client.request(method, f"/shots/{shot_id}{suffix}", headers=minji, json=body)
    missing = client.request(method, f"/shots/{uuid4()}{suffix}", headers=minji, json=body)
    assert response.status_code == missing.status_code == 404
    assert response.json() == missing.json()
    assert response.json()["detail"]["code"] == "shot_not_found"


@pytest.mark.parametrize(
    ("target", "activity", "user_title", "expected"),
    [
        ("모델 대상", "모델 활동", "나의 제목", "나의 제목"),
        ("모델 대상", "모델 활동", None, "모델 대상"),
        (None, "모델 활동", "  ", "모델 활동"),
        (None, None, "", None),
    ],
)
def test_display_title_fallback(client, wookyung, shot_id, db_sessionmaker, target, activity, user_title, expected):
    analyze(db_sessionmaker, shot_id, target=target, activity=activity)
    response = client.patch(
        f"/shots/{shot_id}", headers=wookyung, json={"user_title": user_title, "user_activity": "개인 활동"}
    )
    assert response.status_code == 200
    assert response.json()["user_title"] == ((user_title or "").strip() or None)
    assert response.json()["display_title"] == expected


@pytest.mark.parametrize(
    "body",
    [{"user_title": "가" * 201}, {"user_activity": "가" * 201}, {"user_restored": None}, {"decision": "unknown"}],
)
def test_patch_validates_user_values(client, wookyung, shot_id, body):
    response = client.patch(f"/shots/{shot_id}", headers=wookyung, json=body)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "validation_error"


def test_hide_at_threshold_and_restore(client, wookyung, shot_id, db_sessionmaker):
    below = upload(client, wookyung, key="below").json()["shot_id"]
    analyze(db_sessionmaker, below, p_skip=0.3799)
    analyze(db_sessionmaker, shot_id, p_skip=0.38)

    def ids(**params):
        response = client.get("/shots", headers=wookyung, params=params)
        assert response.status_code == 200
        return {item["shot_id"] for item in response.json()["items"]}

    assert ids() == {below}
    assert ids(include_hidden=True) == {shot_id, below}
    assert ids(hidden_only=True, include_hidden=True) == {shot_id}
    restored = client.patch(f"/shots/{shot_id}", headers=wookyung, json={"user_restored": True}).json()
    assert restored["model_hidden"] is True
    assert restored["hidden"] is False
    assert ids() == {shot_id, below}
    assert ids(hidden_only=True) == set()


def test_hide_threshold_is_configurable(client, wookyung, shot_id, db_sessionmaker, monkeypatch):
    monkeypatch.setenv("SHOT_HIDE_THRESHOLD", "0.61")
    get_settings.cache_clear()
    analyze(db_sessionmaker, shot_id, p_skip=0.6)
    assert client.get(f"/shots/{shot_id}", headers=wookyung).json()["hidden"] is False
    analyze(db_sessionmaker, shot_id, p_skip=0.61)
    assert client.get(f"/shots/{shot_id}", headers=wookyung).json()["hidden"] is True


def test_retry_and_new_result_preserve_user_fields(client, wookyung, shot_id, db_sessionmaker):
    analyze(db_sessionmaker, shot_id, target="처음 분석 대상", p_skip=0.6)
    with db_sessionmaker.begin() as session:
        shot = session.get(Shot, shot_id)
        shot.status = "failed"
        shot.error_code = "analysis_failed"
    path = f"/shots/{shot_id}"
    edits = {
        "user_title": "나의 제목",
        "user_activity": "나의 활동",
        "user_restored": True,
        "decision": "next_year",
    }
    edited = client.patch(path, headers=wookyung, json=edits)
    assert edited.status_code == 200
    assert edited.json()["status"] == "failed"
    response = client.post(f"{path}/analysis/retry", headers=wookyung)
    assert response.status_code == 200
    queued = response.json()
    assert queued["status"] == "queued"
    assert queued["error_code"] is None
    assert {field: queued[field] for field in edits} == edits

    analyze(db_sessionmaker, shot_id, target="새 분석 대상", activity="새 활동", p_skip=0.9)
    done = client.get(path, headers=wookyung).json()
    assert done["target"] == "새 분석 대상"
    assert done["activity"] == "새 활동"
    assert done["status"] == "done"
    assert done["display_title"] == edits["user_title"]
    assert done["model_hidden"] is True
    assert done["hidden"] is False
    assert {field: done[field] for field in edits} == edits

    cleared = client.patch(path, headers=wookyung, json={"user_activity": "  ", "decision": None}).json()
    assert cleared["user_activity"] is None
    assert cleared["decision"] is None
    assert cleared["user_title"] == edits["user_title"]


@pytest.mark.parametrize("status", ["queued", "analyzing", "done"])
def test_retry_rejects_any_state_except_failed(client, wookyung, shot_id, db_sessionmaker, status):
    with db_sessionmaker.begin() as session:
        session.get(Shot, shot_id).status = status
    response = client.post(f"/shots/{shot_id}/analysis/retry", headers=wookyung)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "invalid_shot_state"
    assert client.get(f"/shots/{shot_id}", headers=wookyung).json()["status"] == status


def test_list_pages_with_ties_and_combines_owner_and_filters(client, wookyung, minji, db_sessionmaker):
    timestamp = "2026-04-12T21:03:00+09:00"
    shots = [upload(client, wookyung, key=key, captured_at=timestamp).json()["shot_id"] for key in ("a", "b")]
    older = upload(client, wookyung, key="older", captured_at="2026-03-12T21:03:00+09:00").json()["shot_id"]
    other = upload(client, minji, captured_at=timestamp).json()["shot_id"]
    for key in (*shots, older, other):
        analyze(db_sessionmaker, key)
    client.patch(f"/shots/{older}", headers=wookyung, json={"decision": "past"})
    seen = []
    params = {"category": "food", "decision": "none", "limit": 1}
    while True:
        response = client.get("/shots", headers=wookyung, params=params)
        assert response.status_code == 200
        page = response.json()
        seen.extend(item["shot_id"] for item in page["items"])
        if page["next_cursor"] is None:
            break
        assert len(seen) < 3
        params["cursor"] = page["next_cursor"]
    assert seen == sorted(shots, reverse=True)
    response = client.get("/shots", headers=wookyung, params={"cursor": "***"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_cursor"


def test_account_deletion_removes_only_owners_capture(client, wookyung, minji, storage, auth_admin, shot_id):
    other = upload(client, minji).json()["shot_id"]
    storage.fail_delete = True
    failed = client.delete("/me", headers=wookyung)
    assert failed.status_code == 503
    assert client.get(f"/shots/{shot_id}", headers=wookyung).status_code == 200

    storage.fail_delete = False
    assert client.delete("/me", headers=wookyung).status_code == 200
    assert client.get(f"/shots/{shot_id}", headers=wookyung).status_code == 404
    assert client.get(f"/shots/{other}/preview", headers=minji).status_code == 200
    assert len(storage.files) == 1


def test_title_candidates_put_target_first_and_keep_three(client, wookyung, shot_id, db_sessionmaker):
    assert client.get(f"/shots/{shot_id}", headers=wookyung).json()["title_candidates"] == []
    with db_sessionmaker.begin() as session:
        session.get(Shot, shot_id).apply_analysis_result(
            target=" 별빛 빵집 ",
            activity=None,
            action_type="EAT",
            category_id="food",
            category_version=2,
            p_skip=0.1,
            title_candidates=("소금빵", "별빛 빵집", " ", "소금빵", "성수동 지도", "네 번째"),
        )
    item = client.get(f"/shots/{shot_id}", headers=wookyung).json()
    assert item["title_candidates"] == ["별빛 빵집", "소금빵", "성수동 지도"]

    # 앱이 후보를 고르면 user_title로 저장하고, 후보 목록은 그대로예요.
    picked = client.patch(f"/shots/{shot_id}", headers=wookyung, json={"user_title": "소금빵"}).json()
    assert (picked["display_title"], picked["title_candidates"][0]) == ("소금빵", "별빛 빵집")


@pytest.mark.parametrize(("p_skip", "expected"), [(0.1, "별빛 빵집"), (0.9, None)])
def test_shown_shot_without_target_uses_first_candidate(client, wookyung, shot_id, db_sessionmaker, p_skip, expected):
    """보여 주는 캡처는 "제목 없음" 대신 1등 후보를 제목으로 써요. 숨긴 캡처는 그대로예요."""
    with db_sessionmaker.begin() as session:
        session.get(Shot, shot_id).apply_analysis_result(
            target=None,
            activity=None,
            action_type="EAT",
            category_id="food",
            category_version=2,
            p_skip=p_skip,
            title_candidates=(" ", "별빛 빵집", "소금빵"),
        )
    item = client.get(f"/shots/{shot_id}", headers=wookyung).json()
    assert item["target"] == expected
    assert item["title_candidates"] == ["별빛 빵집", "소금빵"]


@pytest.mark.parametrize(("target", "hidden", "expected"), [(None, True, None), ("별빛 빵집", False, "별빛 빵집")])
def test_gp2_hides_shot_without_target(client, wookyung, shot_id, db_sessionmaker, target, hidden, expected):
    """gp2-v1(KAN-130)은 제목 구간이 기준을 못 넘으면 제목 없이 와요. 숨김 점수가 낮아도 숨기고 1등 후보를 쓰지 않아요."""
    with db_sessionmaker.begin() as session:
        session.get(Shot, shot_id).apply_analysis_result(
            target=target,
            activity=None,
            action_type="EAT",
            category_id="food",
            category_version=2,
            p_skip=0.1,
            hide_threshold=0.77,
            title_candidates=("별빛 빵집",) if target else (),
            hide_without_title=True,
        )
    item = client.get(f"/shots/{shot_id}", headers=wookyung).json()
    assert (item["model_hidden"], item["target"]) == (hidden, expected)


def test_preview_width_returns_small_thumbnail(client, wookyung, storage):
    """KAN-106: 전체 캡처 목록은 줄인 그림을 받아요. width가 없으면 원본 그대로예요."""
    with BytesIO() as out, Image.new("RGB", (1200, 2400), "white") as image:
        image.save(out, "PNG")
        shot = upload(client, wookyung, image=out.getvalue()).json()
    path = f"/shots/{shot['shot_id']}/preview"
    with Image.open(BytesIO(client.get(path, headers=wookyung, params={"width": 360}).content)) as thumb:
        assert max(thumb.size) == 360
    with Image.open(BytesIO(client.get(path, headers=wookyung).content)) as full:
        assert full.size == (1200, 2400)
    assert client.get(path, headers=wookyung, params={"width": 10}).status_code == 422


def test_upload_race_returns_first_shot_and_removes_extra_file(client, wookyung, storage, monkeypatch):
    """이미지 변환과 저장소 업로드는 잠금 밖에서 해요(KAN-116). 그사이 같은 캡처가 먼저 들어오면 먼저 들어온 캡처를 돌려주고 새 파일은 지워요."""
    import app.shots as shots

    first = upload(client, wookyung)
    assert first.status_code == 201
    real_find = shots._find_upload
    calls = {"n": 0}

    def miss_first_check(session, user_id, client_shot_id):
        calls["n"] += 1
        return None if calls["n"] == 1 else real_find(session, user_id, client_shot_id)

    monkeypatch.setattr(shots, "_find_upload", miss_first_check)
    again = upload(client, wookyung)
    assert again.status_code == 200
    assert again.json()["shot_id"] == first.json()["shot_id"]
    assert len(storage.files) == 1


def test_delete_shot_frees_the_limit_and_keeps_bucket_item(client, wookyung, minji, storage, db_sessionmaker, monkeypatch):
    """KAN-144: 캡처를 지우면 파일, 작업, 결과가 사라지고 한도도 한 장 비어요. 버킷 항목은 남아요."""
    monkeypatch.setenv("SHOT_UPLOAD_LIMIT", "1")
    get_settings.cache_clear()
    shot_id = upload(client, wookyung).json()["shot_id"]
    created = client.post("/bucket/items", headers=wookyung, json={"title": "빵집 가기", "shot_ids": [shot_id]})
    assert created.status_code == 201

    assert client.delete(f"/shots/{shot_id}", headers=minji).status_code == 404
    assert client.delete(f"/shots/{shot_id}", headers=wookyung).status_code == 204

    assert storage.files == {}
    assert client.get(f"/shots/{shot_id}", headers=wookyung).status_code == 404
    assert client.delete(f"/shots/{shot_id}", headers=wookyung).status_code == 404
    with db_sessionmaker() as session:
        assert session.scalar(select(Job).where(Job.shot_id == shot_id)) is None
    [item] = client.get("/bucket", headers=wookyung).json()["items"]
    assert item["title"] == "빵집 가기"
    assert upload(client, wookyung, key="next-shot").status_code == 201


def test_delete_shot_keeps_row_when_storage_fails(client, wookyung, storage, shot_id, monkeypatch):
    def broken(paths):
        raise StorageError("끊김")

    monkeypatch.setattr(storage, "delete_many", broken)
    assert client.delete(f"/shots/{shot_id}", headers=wookyung).status_code == 503
    assert client.get(f"/shots/{shot_id}", headers=wookyung).status_code == 200
