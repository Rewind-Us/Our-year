"""아이폰이 읽은 글자만 올리는 캡처(KAN-128). 이미지는 서버에 없고, 글자 원문은 분석이 끝나면 지워요."""

import pytest
from sqlalchemy import select

from app import shot_analysis, worker
from app.config import get_settings
from app.models import SHOT_JOB_KIND, Job, Shot
from app.shot_analysis import ShotResult
from scripts.copy_storage_to_r2 import stored_paths
from tests.test_me import login_as

pytestmark = pytest.mark.usefixtures("storage")

LINES = [
    # 좌표를 반올림하면 문단 합치기가 학습 때와 달라져서, 소수를 그대로 저장해야 해요.
    {"t": "별빛 빵집", "x": 0.12345678901234567, "y": 0.2, "w": 0.4, "h": 0.03, "c": 1.0},
    {"t": "소금빵이 맛있는 곳", "x": 0.1, "y": 0.3, "w": 0.5, "h": 0.02, "c": 0.5},
]


@pytest.fixture(autouse=True)
def worker_settings(monkeypatch):
    monkeypatch.setenv("ANALYSIS_RUNNER", "worker")
    monkeypatch.setenv("SHOT_ANALYZER", "mock")
    monkeypatch.setenv("SHOT_HIDE_THRESHOLD", "0.38")
    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()


OCR = {"w": 1179, "h": 2556, "lines": LINES}


def send_text(client, headers, key="shot-a", lines=LINES, **fields):
    body = {"client_shot_id": key, "consent": True, "ocr": {**OCR, "lines": lines}, **fields}
    return client.post("/shots/text", headers=headers, json=body)


def use_analyzer(monkeypatch, result=None, error=None):
    seen = []

    def analyzer(capture):
        seen.append(capture)
        if error is not None:
            raise error
        return result or ShotResult("별빛 빵집", None, "EAT", "food", 0.1, ("별빛 빵집",))

    monkeypatch.setattr(shot_analysis, "get_shot_analyzer", lambda settings: analyzer)
    return seen


def saved_text(db_sessionmaker, shot_id):
    with db_sessionmaker() as session:
        return session.get(Shot, shot_id).ocr


def test_text_upload_stores_no_image(client, wookyung, storage, db_sessionmaker):
    response = send_text(client, wookyung, captured_at="2026-04-12T21:03:00+09:00")
    assert response.status_code == 201
    item = response.json()
    assert (item["status"], item["saved_at"], item["preview_url"]) == ("queued", "2026-04-12T12:03:00Z", None)
    assert "ocr" not in item
    assert storage.files == {}
    assert saved_text(db_sessionmaker, item["shot_id"]) == OCR
    with db_sessionmaker() as session:
        job = session.scalars(select(Job)).one()
        assert (job.kind, job.shot_id, job.status) == (SHOT_JOB_KIND, item["shot_id"], "queued")
    preview = client.get(f"/shots/{item['shot_id']}/preview", headers=wookyung)
    assert preview.status_code == 404
    assert preview.json()["detail"]["code"] == "shot_image_not_found"


def test_worker_analyzes_lines_then_deletes_them(
    client, wookyung, storage, db_sessionmaker, worker_settings, monkeypatch
):
    seen = use_analyzer(monkeypatch)
    shot_id = send_text(client, wookyung).json()["shot_id"]
    assert worker.run_once(db_sessionmaker, worker_settings, storage=storage)
    assert (seen[0].ocr, seen[0].image) == (OCR, None)
    item = client.get(f"/shots/{shot_id}", headers=wookyung).json()
    assert (item["status"], item["target"], item["preview_url"]) == ("done", "별빛 빵집", None)
    assert saved_text(db_sessionmaker, shot_id) is None
    assert storage.files == {}


def test_failed_analysis_deletes_lines_and_retry_needs_them_again(
    client, wookyung, storage, db_sessionmaker, worker_settings, monkeypatch
):
    use_analyzer(monkeypatch, error=RuntimeError("별빛 빵집"))
    shot_id = send_text(client, wookyung).json()["shot_id"]
    assert worker.run_once(db_sessionmaker, worker_settings, storage=storage)
    assert client.get(f"/shots/{shot_id}", headers=wookyung).json()["error_code"] == "analysis_error"
    assert saved_text(db_sessionmaker, shot_id) is None

    retry = f"/shots/{shot_id}/analysis/retry"
    without = client.post(retry, headers=wookyung)
    assert without.status_code == 422
    assert without.json()["detail"]["code"] == "shot_text_required"
    assert client.get(f"/shots/{shot_id}", headers=wookyung).json()["status"] == "failed"

    again = client.post(retry, headers=wookyung, json={"ocr": OCR})
    assert (again.status_code, again.json()["status"]) == (200, "queued")
    assert saved_text(db_sessionmaker, shot_id) == OCR


def test_expired_job_deletes_lines(client, wookyung, db_sessionmaker):
    shot_id = send_text(client, wookyung).json()["shot_id"]
    with db_sessionmaker.begin() as session:
        job = session.scalars(select(Job)).one()
        job.created_at = job.created_at.replace(year=2020)
    assert client.get(f"/shots/{shot_id}", headers=wookyung).json()["error_code"] == "analysis_timeout"
    assert saved_text(db_sessionmaker, shot_id) is None


def test_same_capture_is_kept_once_whichever_way_it_came(client, wookyung, storage, db_sessionmaker):
    first = send_text(client, wookyung).json()
    again = send_text(client, wookyung, lines=[])
    assert (again.status_code, again.json()) == (200, first)
    image = client.post(
        "/shots",
        headers=wookyung,
        data={"client_shot_id": "shot-a", "consent": "true"},
        files={"file": ("capture.png", b"other", "image/png")},
    )
    assert (image.status_code, image.json()) == (200, first)
    assert storage.files == {}
    with db_sessionmaker() as session:
        assert len(session.scalars(select(Job)).all()) == 1


def test_text_upload_follows_limit_and_consent(client, wookyung, monkeypatch):
    denied = send_text(client, wookyung, consent=False)
    assert (denied.status_code, denied.json()["detail"]["code"]) == (403, "consent_required")
    monkeypatch.setenv("SHOT_UPLOAD_LIMIT", "1")
    get_settings.cache_clear()
    assert send_text(client, wookyung).status_code == 201
    full = send_text(client, wookyung, key="shot-b")
    assert (full.status_code, full.json()["detail"]["code"]) == (422, "shot_count_out_of_range")
    newcomer = login_as("7a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d")
    assert send_text(client, newcomer).status_code == 403


@pytest.mark.parametrize(
    "line",
    [
        {**LINES[0], "x": "NaN"},
        {**LINES[0], "h": 5},
        {**LINES[0], "t": "가" * 1001},
        {"t": "좌표 없음"},
    ],
)
def test_text_upload_rejects_bad_lines_without_echo(client, wookyung, line):
    response = send_text(client, wookyung, lines=[line])
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "validation_error"
    assert line["t"] not in response.text


def test_text_upload_accepts_no_text_and_drops_nul(client, wookyung, db_sessionmaker):
    empty = send_text(client, wookyung, lines=[])
    assert empty.status_code == 201
    assert saved_text(db_sessionmaker, empty.json()["shot_id"])["lines"] == []
    # PostgreSQL jsonb는 NUL 글자를 저장하지 못해요.
    nul = send_text(client, wookyung, key="shot-b", lines=[{**LINES[0], "t": "별빛\x00 빵집"}])
    assert nul.status_code == 201
    assert saved_text(db_sessionmaker, nul.json()["shot_id"])["lines"][0]["t"] == "별빛 빵집"


def test_mock_analyzer_works_on_lines(client, wookyung, storage, db_sessionmaker, worker_settings):
    shot_id = send_text(client, wookyung).json()["shot_id"]
    assert worker.run_once(db_sessionmaker, worker_settings, storage=storage)
    assert client.get(f"/shots/{shot_id}", headers=wookyung).json()["status"] == "done"


def test_account_deletion_and_r2_copy_skip_captures_without_file(
    client, wookyung, storage, auth_admin, db_sessionmaker
):
    assert send_text(client, wookyung).status_code == 201
    with db_sessionmaker() as session:
        assert stored_paths(session) == []
    assert client.request("DELETE", "/me", headers=wookyung, json={}).status_code == 200
    with db_sessionmaker() as session:
        assert session.scalars(select(Shot)).all() == []
