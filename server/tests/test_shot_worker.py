"""캡처 분석 작업을 실제 업로드, 워커와 다시 분석 API를 통해 확인해요."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import logging
import re
import sys
from threading import Barrier

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app import analysis, shot_analysis, worker
from app.config import get_settings
from app.db import Base, get_sessionmaker
from app.main import app
from app.models import SHOT_JOB_KIND, Job, utc_now
from app.shot_analysis import ShotResult
from tests.helpers import FAKE_PNG, onboard
from tests.test_me import WOOKYUNG
from tests.test_retry_reselect import both_submit, read_room
from tests.test_shots import upload

pytestmark = pytest.mark.usefixtures("storage")


@pytest.fixture
def worker_settings(monkeypatch):
    monkeypatch.setenv("ANALYSIS_RUNNER", "worker")
    monkeypatch.setenv("SHOT_ANALYZER", "mock")
    monkeypatch.setenv("SHOT_HIDE_THRESHOLD", "0.38")
    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()


def upload_id(client, user, **fields):
    response = upload(client, user, **fields)
    assert response.status_code == 201
    assert response.json()["status"] == "queued"
    return response.json()["shot_id"]


def shot_job(make_session, shot_id, status):
    with make_session() as session:
        return session.scalars(select(Job).where(Job.shot_id == shot_id, Job.status == status)).one()


def capture(client, user, shot_id):
    response = client.get(f"/shots/{shot_id}", headers=user)
    assert response.status_code == 200
    return response.json()


def test_inline_analyzes_after_returning_queued(client, wookyung, db_sessionmaker, monkeypatch):
    monkeypatch.setenv("SHOT_ANALYZER", "mock")
    get_settings.cache_clear()
    shot_id = upload_id(client, wookyung)
    item = capture(client, wookyung, shot_id)
    assert item["status"] == "done"
    expected = shot_analysis.mock_analyzer(
        shot_analysis.ShotInput(FAKE_PNG, "image/png", utc_now())
    )
    assert (item["target"], item["activity"], item["p_skip"]) == (expected.target, expected.activity, expected.p_skip)
    assert item["title_candidates"] == ([expected.target] if expected.target else []) + [
        c for c in expected.title_candidates if c != expected.target
    ][: 3 - (1 if expected.target else 0)]
    assert upload(client, wookyung).json() == item
    with db_sessionmaker() as session:
        job = session.scalars(select(Job)).one()
        assert (job.kind, job.status, job.progress_done, job.progress_total) == (SHOT_JOB_KIND, "succeeded", 1, 1)


def test_concurrent_workers_process_capture_once(
    client, storage, worker_settings, tmp_path, monkeypatch
):
    # 동시 요청이 서로 다른 DB 연결을 쓰도록 파일 기반 SQLite를 사용해요.
    engine = create_engine(f"sqlite:///{tmp_path / 'queue.db'}")
    Base.metadata.create_all(engine)
    make_session = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setitem(app.dependency_overrides, get_sessionmaker, lambda: make_session)
    wookyung = onboard(client, WOOKYUNG, "우경")
    shot_id = upload_id(client, wookyung)
    calls = []

    def analyzer(item):
        calls.append(item)
        return ShotResult("가상 대상", None, "VISIT", "other", 0.1)

    monkeypatch.setattr(shot_analysis, "get_shot_analyzer", lambda _: analyzer)
    ready = Barrier(2)

    def run():
        ready.wait(timeout=5)
        return worker.run_once(make_session, worker_settings, storage=storage)

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: run(), range(2)))
        assert Counter(results) == {True: 1, False: 1}
        assert len(calls) == 1
        assert calls[0].image == FAKE_PNG
        assert calls[0].content_type == "image/png"
        assert shot_job(make_session, shot_id, "succeeded").progress_done == 1
    finally:
        engine.dispose()


def test_worker_takes_recent_capture_and_rotates_owners(
    client, wookyung, minji, storage, worker_settings, db_sessionmaker
):
    old = upload_id(client, wookyung, key="w-old", captured_at="2026-01-01T00:00:00Z")
    new = upload_id(client, wookyung, key="w-new", captured_at="2026-03-01T00:00:00Z")
    other = upload_id(client, minji, captured_at="2026-02-01T00:00:00Z")
    for shot_id in (new, other, old):
        assert worker.run_once(db_sessionmaker, worker_settings, storage=storage)
        shot_job(db_sessionmaker, shot_id, "succeeded")
    assert not worker.run_once(db_sessionmaker, worker_settings, storage=storage)


def test_failed_analysis_retry_preserves_user_edits(
    client, wookyung, worker_settings, storage, db_sessionmaker, monkeypatch
):
    shot_id = upload_id(client, wookyung)

    def fail(_capture):
        raise RuntimeError("가상 분석 실패")

    monkeypatch.setattr(shot_analysis, "get_shot_analyzer", lambda _: fail)
    assert worker.run_once(db_sessionmaker, worker_settings, storage=storage)
    assert capture(client, wookyung, shot_id)["error_code"] == "analysis_error"
    failed = shot_job(db_sessionmaker, shot_id, "failed")
    edits = {"user_title": "나의 제목", "user_activity": "나의 활동", "user_restored": True, "decision": "next_year"}
    assert client.patch(f"/shots/{shot_id}", headers=wookyung, json=edits).status_code == 200

    result = ShotResult(None, None, None, None, 0.38)
    monkeypatch.setattr(shot_analysis, "get_shot_analyzer", lambda _: lambda _capture: result)
    path = f"/shots/{shot_id}/analysis/retry"
    assert client.post(path, headers=wookyung).json()["status"] == "queued"
    assert client.post(path, headers=wookyung).status_code == 409
    replacement = shot_job(db_sessionmaker, shot_id, "queued")
    assert replacement.id != failed.id
    assert worker.run_once(db_sessionmaker, worker_settings, storage=storage)
    item = capture(client, wookyung, shot_id)
    assert item["status"] == "done"
    assert item["error_code"] is None
    assert item["target"] is item["activity"] is None
    assert item["model_hidden"] is True
    assert item["hidden"] is False
    assert {key: item[key] for key in edits} == edits


def test_model_selection_fails_with_clear_code(client, wookyung, worker_settings, storage, db_sessionmaker):
    shot_id = upload_id(client, wookyung)
    settings = worker_settings.model_copy(update={"shot_analyzer": "model", "shot_model_dir": None})
    assert worker.run_once(db_sessionmaker, settings, storage=storage)
    assert capture(client, wookyung, shot_id)["error_code"] == "shot_model_not_configured"


@pytest.mark.parametrize("state", ["queued", "processing"])
def test_expired_capture_job_fails_with_matching_capture(
    client, wookyung, worker_settings, storage, db_sessionmaker, state
):
    shot_id = upload_id(client, wookyung)
    job_id = shot_job(db_sessionmaker, shot_id, "queued").id
    with db_sessionmaker.begin() as session:
        if state == "processing":
            assert analysis.claim_job(session, job_id)
    with db_sessionmaker.begin() as session:
        job = session.get(Job, job_id)
        if state == "queued":
            job.created_at = utc_now() - timedelta(seconds=worker_settings.analysis_queue_timeout_seconds + 10)
        else:
            job.started_at = utc_now() - timedelta(seconds=worker_settings.analysis_timeout_seconds + 10)
    if state == "queued":
        assert not worker.run_once(db_sessionmaker, worker_settings, storage=storage)
    item = capture(client, wookyung, shot_id)
    assert (item["status"], item["error_code"]) == ("failed", "analysis_timeout")
    assert shot_job(db_sessionmaker, shot_id, "failed").error_code == "analysis_timeout"


def test_result_after_timeout_is_discarded(
    client, wookyung, worker_settings, storage, db_sessionmaker, monkeypatch
):
    shot_id = upload_id(client, wookyung)
    job_id = shot_job(db_sessionmaker, shot_id, "queued").id

    def slow(_capture):
        with db_sessionmaker.begin() as session:
            session.get(Job, job_id).started_at = utc_now() - timedelta(
                seconds=worker_settings.analysis_timeout_seconds + 10
            )
        assert capture(client, wookyung, shot_id)["status"] == "failed"
        return ShotResult("늦게 나온 제목", None, None, None, 0.1)

    monkeypatch.setattr(shot_analysis, "get_shot_analyzer", lambda _: slow)
    assert worker.run_once(db_sessionmaker, worker_settings, storage=storage)
    item = capture(client, wookyung, shot_id)
    assert item["target"] is None
    assert item["error_code"] == "analysis_timeout"


def test_worker_handles_linking_and_capture_from_same_queue(
    client, full_room, wookyung, minji, worker_settings, storage, db_sessionmaker
):
    linking_id = both_submit(client, full_room, wookyung, minji)[2]["job_id"]
    shot_id = upload_id(client, wookyung)
    assert worker.run_once(db_sessionmaker, worker_settings, storage=storage)
    assert worker.run_once(db_sessionmaker, worker_settings, storage=storage)
    assert client.get(f"/jobs/{linking_id}", headers=wookyung).json()["status"] == "succeeded"
    assert read_room(client, minji, full_room)["status"] == "reviewing"
    assert capture(client, wookyung, shot_id)["status"] == "done"



def test_worker_logs_time_and_peak_memory(client, wookyung, storage, worker_settings, db_sessionmaker, caplog):
    # 배포 뒤 "방 하나 처리 시간, 최대 메모리"를 로그에서 읽어요(KAN-47 완료 기준).

    upload_id(client, wookyung)
    with caplog.at_level(logging.INFO, logger="app.worker"):
        assert worker.run_once(db_sessionmaker, worker_settings, storage=storage)
    finished = [r.getMessage() for r in caplog.records if "끝(" in r.getMessage()]
    assert len(finished) == 1
    # 운영(리눅스)과 Windows는 MB로 재요. 잴 수 없는 곳이면 "알 수 없음"이에요.
    assert re.search(r"끝\(shot_analysis, \d+\.\d초, 최대 메모리 (\d+MB|알 수 없음)\)$", finished[0])


def test_peak_memory_is_measured_on_linux_and_windows():
    peak = worker.peak_memory_mb()
    if sys.platform.startswith("linux"):  # 운영(Fly.io)은 리눅스라 꼭 재요.
        assert peak is not None and peak > 1
    else:
        assert peak is None or peak > 0


def test_failed_analysis_logs_error_type_and_place_without_message(
    client, wookyung, worker_settings, storage, db_sessionmaker, monkeypatch, caplog
):
    upload_id(client, wookyung)

    def fail(_capture):
        raise ValueError("캡처 속 비밀 글자")

    monkeypatch.setattr(shot_analysis, "get_shot_analyzer", lambda _: fail)
    with caplog.at_level(logging.WARNING, logger="app.shot_analysis"):
        assert worker.run_once(db_sessionmaker, worker_settings, storage=storage)
    messages = [r.getMessage() for r in caplog.records if "실패" in r.getMessage()]
    assert len(messages) == 1
    assert "ValueError" in messages[0]
    assert "test_shot_worker.py" in messages[0] and "fail" in messages[0]
    assert "비밀" not in messages[0]


def test_worker_takes_linking_before_older_captures(
    client, full_room, wookyung, minji, worker_settings, storage, db_sessionmaker
):
    shot_ids = [upload_id(client, user, key=f"early-{i}") for i, user in enumerate((wookyung, minji, wookyung))]
    linking_id = both_submit(client, full_room, wookyung, minji)[2]["job_id"]
    assert worker.run_once(db_sessionmaker, worker_settings, storage=storage)
    assert client.get(f"/jobs/{linking_id}", headers=wookyung).json()["status"] == "succeeded"
    assert all(capture(client, owner, shot_id)["status"] != "done"
               for owner, shot_id in zip((wookyung, minji, wookyung), shot_ids))


def big_png(width=1206, height=2622):
    import io
    import random

    from PIL import Image

    # 사진과 글자가 섞인 실제 캡처처럼 압축이 잘 안 되는 PNG예요(아이폰 캡처 원본은 장당 1~2.5MB).
    rng = random.Random(0)
    image = Image.new("RGB", (width, height), "white")
    band = height // 4  # 사진이 들어간 부분만 잡음으로 채워요. 5MB 업로드 한도 안이에요.
    image.paste(Image.frombytes("RGB", (width, band), rng.randbytes(width * band * 3)), (0, height // 3))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def test_finished_capture_is_kept_as_small_jpeg(
    client, wookyung, worker_settings, storage, db_sessionmaker
):
    original = big_png()
    shot_id = upload_id(client, wookyung, key="big", image=original)
    assert worker.run_once(db_sessionmaker, worker_settings, storage=storage)

    assert capture(client, wookyung, shot_id)["status"] == "done"
    (path, (data, content_type)), = storage.files.items()
    assert path.endswith(".compact.jpg") and content_type == "image/jpeg"
    assert len(data) < len(original) / 3
    preview = client.get(f"/shots/{shot_id}/preview", headers=wookyung)
    assert preview.status_code == 200 and preview.headers["content-type"] == "image/jpeg"
    assert preview.content == data
    thumb = client.get(f"/shots/{shot_id}/preview?width=360", headers=wookyung)
    assert thumb.status_code == 200 and thumb.content[:2] == b"\xff\xd8"


def test_failed_capture_keeps_original(client, wookyung, worker_settings, storage, db_sessionmaker, monkeypatch):
    def fail(_capture):
        raise RuntimeError("boom")

    monkeypatch.setattr(shot_analysis, "get_shot_analyzer", lambda _settings: fail)
    original = big_png(300, 600)
    shot_id = upload_id(client, wookyung, key="fails", image=original)
    assert worker.run_once(db_sessionmaker, worker_settings, storage=storage)
    assert capture(client, wookyung, shot_id)["status"] == "failed"
    (path, (data, content_type)), = storage.files.items()
    assert not path.endswith(".compact.jpg") and data == original and content_type == "image/png"


def test_compaction_can_be_turned_off(client, wookyung, storage, db_sessionmaker, monkeypatch, worker_settings):
    monkeypatch.setenv("SHOT_STORED_MAX_EDGE", "0")
    get_settings.cache_clear()
    settings = get_settings()
    original = big_png(300, 600)
    upload_id(client, wookyung, key="keep", image=original)
    assert worker.run_once(db_sessionmaker, settings, storage=storage)
    (_path, (data, _type)), = storage.files.items()
    assert data == original
