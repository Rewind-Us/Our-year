"""캡처가 분석해 보지도 못하고 실패하지 않아요(KAN-141): 오래 기다림, 워커가 꺼짐, 저장소 끊김, 모델 고장."""

from datetime import timedelta
import threading

import pytest
from sqlalchemy import func, select

from app import analysis, shot_analysis, worker
from app.models import Job, utc_now
from app.shot_analysis import SHOT_JOB_LIMIT, ShotAnalyzerUnavailable, ShotResult
from app.storage import StorageError, StorageNotFound
from tests.helpers import FAKE_PNG
from tests.test_retry_reselect import both_submit, read_room
from tests.test_shot_text import OCR, saved_text, send_text, use_analyzer
from tests.test_shot_worker import capture, shot_job, upload_id, worker_settings  # noqa: F401

pytestmark = pytest.mark.usefixtures("storage", "worker_settings")


@pytest.fixture
def run(db_sessionmaker, worker_settings, storage):  # noqa: F811
    return lambda: worker.run_once(db_sessionmaker, worker_settings, storage=storage)


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    monkeypatch.setattr(shot_analysis, "DOWNLOAD_RETRY_WAITS", (0, 0))


def change_job(make_session, shot_id, **values):
    with make_session.begin() as session:
        job = session.scalars(
            select(Job).where(Job.shot_id == shot_id, Job.status.in_(("queued", "processing")))
        ).one()
        for name, value in values.items():
            setattr(job, name, value)
        return job.id


def stop_worker_midway(make_session, shot_id, settings):
    """워커가 작업을 가져간 뒤 꺼져서 분석 제한 시간이 지난 상태를 만들어요."""
    job_id = change_job(make_session, shot_id)
    with make_session() as session:
        assert analysis.claim_job(session, job_id)
    change_job(
        make_session, shot_id, started_at=utc_now() - timedelta(seconds=settings.analysis_timeout_seconds + 10)
    )
    return job_id


def jobs_of(make_session, shot_id):
    with make_session() as session:
        return session.scalar(select(func.count()).select_from(Job).where(Job.shot_id == shot_id))


# --- 오래 기다린 캡처 ---


@pytest.mark.parametrize("waited", [timedelta(hours=2), timedelta(days=6)])
def test_long_wait_is_not_a_failure(client, wookyung, db_sessionmaker, run, waited):
    shot_id = send_text(client, wookyung).json()["shot_id"]
    change_job(db_sessionmaker, shot_id, created_at=utc_now() - waited)
    assert capture(client, wookyung, shot_id)["status"] == "queued"
    assert run()
    assert capture(client, wookyung, shot_id)["status"] == "done"


def test_wait_limit_fails_capture_and_deletes_lines(client, wookyung, db_sessionmaker, worker_settings, run):  # noqa: F811
    shot_id = send_text(client, wookyung).json()["shot_id"]
    waited = timedelta(seconds=worker_settings.shot_queue_timeout_seconds + 10)
    change_job(db_sessionmaker, shot_id, created_at=utc_now() - waited)
    assert not run()
    item = capture(client, wookyung, shot_id)
    assert (item["status"], item["error_code"]) == ("failed", "analysis_timeout")
    assert saved_text(db_sessionmaker, shot_id) is None


# --- 분석하다 워커가 꺼진 캡처 ---


def test_capture_is_requeued_when_worker_stops_midway(client, wookyung, db_sessionmaker, worker_settings, run):  # noqa: F811
    shot_id = send_text(client, wookyung).json()["shot_id"]
    first_waiting = shot_job(db_sessionmaker, shot_id, "queued").created_at
    stop_worker_midway(db_sessionmaker, shot_id, worker_settings)
    item = capture(client, wookyung, shot_id)
    assert (item["status"], item["error_code"]) == ("queued", None)
    assert saved_text(db_sessionmaker, shot_id) == OCR
    assert shot_job(db_sessionmaker, shot_id, "failed").error_code == "analysis_timeout"
    assert shot_job(db_sessionmaker, shot_id, "queued").created_at == first_waiting
    assert run()
    assert capture(client, wookyung, shot_id)["status"] == "done"
    assert saved_text(db_sessionmaker, shot_id) is None


def test_capture_that_keeps_stopping_worker_fails_for_good(
    client, wookyung, db_sessionmaker, worker_settings, run  # noqa: F811
):
    shot_id = send_text(client, wookyung).json()["shot_id"]
    for _ in range(SHOT_JOB_LIMIT - 1):
        stop_worker_midway(db_sessionmaker, shot_id, worker_settings)
        assert capture(client, wookyung, shot_id)["status"] == "queued"
    stop_worker_midway(db_sessionmaker, shot_id, worker_settings)
    assert not run()
    item = capture(client, wookyung, shot_id)
    assert (item["status"], item["error_code"]) == ("failed", "analysis_timeout")
    assert jobs_of(db_sessionmaker, shot_id) == SHOT_JOB_LIMIT
    assert saved_text(db_sessionmaker, shot_id) is None


def test_failed_before_goes_after_fresh_captures(client, wookyung, db_sessionmaker, worker_settings, run):  # noqa: F811
    old = upload_id(client, wookyung, key="r-old", captured_at="2026-01-01T00:00:00Z")
    new = upload_id(client, wookyung, key="r-new", captured_at="2026-03-01T00:00:00Z")
    stop_worker_midway(db_sessionmaker, new, worker_settings)
    assert run()
    assert capture(client, wookyung, old)["status"] == "done"
    assert capture(client, wookyung, new)["status"] == "queued"
    assert run()
    assert capture(client, wookyung, new)["status"] == "done"


def test_late_result_of_requeued_job_is_discarded(
    client, wookyung, worker_settings, db_sessionmaker, run, monkeypatch  # noqa: F811
):
    shot_id = upload_id(client, wookyung)

    def slow(_capture):
        started = utc_now() - timedelta(seconds=worker_settings.analysis_timeout_seconds + 10)
        change_job(db_sessionmaker, shot_id, started_at=started)
        assert capture(client, wookyung, shot_id)["status"] == "queued"
        return ShotResult("늦게 나온 제목", None, None, None, 0.1)

    monkeypatch.setattr(shot_analysis, "get_shot_analyzer", lambda _: slow)
    assert run()
    item = capture(client, wookyung, shot_id)
    assert (item["status"], item["target"]) == ("queued", None)


def test_slow_result_is_kept_when_nobody_requeued_it(
    client, wookyung, worker_settings, db_sessionmaker, run, monkeypatch  # noqa: F811
):
    shot_id = upload_id(client, wookyung)

    def slow(_capture):
        started = utc_now() - timedelta(seconds=worker_settings.analysis_timeout_seconds + 10)
        change_job(db_sessionmaker, shot_id, started_at=started)
        return ShotResult("별빛 빵집", None, None, None, 0.1)

    monkeypatch.setattr(shot_analysis, "get_shot_analyzer", lambda _: slow)
    assert run()
    item = capture(client, wookyung, shot_id)
    assert (item["status"], item["target"]) == ("done", "별빛 빵집")


# --- 저장소 ---


def break_storage(monkeypatch, storage, *errors):
    """errors를 차례로 내고, 다 내면 파일을 돌려줘요."""
    left, calls = list(errors), []

    def download(path):
        calls.append(path)
        if left:
            raise left.pop(0)
        return FAKE_PNG

    monkeypatch.setattr(storage, "download", download)
    return calls


def test_short_storage_error_is_retried_in_place(client, wookyung, storage, db_sessionmaker, run, monkeypatch):
    shot_id = upload_id(client, wookyung)
    calls = break_storage(monkeypatch, storage, StorageError("끊김"), StorageError("끊김"))
    assert run()
    assert capture(client, wookyung, shot_id)["status"] == "done"
    assert len(calls) == 3 and jobs_of(db_sessionmaker, shot_id) == 1


def test_long_storage_error_requeues_then_fails(client, wookyung, storage, db_sessionmaker, run, monkeypatch):
    shot_id = upload_id(client, wookyung)
    break_storage(monkeypatch, storage, *[StorageError("끊김")] * 100)
    for _ in range(SHOT_JOB_LIMIT - 1):
        assert run()
        assert capture(client, wookyung, shot_id)["status"] == "queued"
    assert run()
    item = capture(client, wookyung, shot_id)
    assert (item["status"], item["error_code"]) == ("failed", "storage_unavailable")
    assert not run()


def test_missing_file_fails_at_once(client, wookyung, storage, db_sessionmaker, run, monkeypatch):
    shot_id = upload_id(client, wookyung)
    calls = break_storage(monkeypatch, storage, StorageNotFound("없음"))
    assert run()
    item = capture(client, wookyung, shot_id)
    assert (item["status"], item["error_code"]) == ("failed", "storage_unavailable")
    assert len(calls) == 1


# --- 모델 고장 ---


def test_broken_model_leaves_captures_queued(client, wookyung, db_sessionmaker, run, monkeypatch):
    shot_ids = [send_text(client, wookyung, key=f"m-{i}").json()["shot_id"] for i in range(3)]
    use_analyzer(monkeypatch, error=ShotAnalyzerUnavailable())
    for _ in range(SHOT_JOB_LIMIT + 1):  # 몇 번을 가져가도 시도한 횟수로 세지 않아요.
        with pytest.raises(ShotAnalyzerUnavailable):
            run()
    for shot_id in shot_ids:
        assert capture(client, wookyung, shot_id)["status"] == "queued"
        assert saved_text(db_sessionmaker, shot_id) == OCR
        assert shot_job(db_sessionmaker, shot_id, "queued").started_at is None
        assert jobs_of(db_sessionmaker, shot_id) == 1
    use_analyzer(monkeypatch)  # 고친 뒤
    assert [run() for _ in range(4)] == [True, True, True, False]


def test_worker_keeps_linking_while_model_is_broken(
    client, full_room, wookyung, minji, worker_settings, storage, db_sessionmaker, monkeypatch  # noqa: F811
):
    shot_id = send_text(client, wookyung).json()["shot_id"]
    use_analyzer(monkeypatch, error=ShotAnalyzerUnavailable())
    original, stop, taken = worker.run_once, threading.Event(), []

    def watched(make_session, settings, *, kinds):
        taken.append(kinds)
        if len(taken) == 2:  # 캡처를 멈춘 뒤에 들어온 잇기 작업
            both_submit(client, full_room, wookyung, minji)
        if len(taken) == 4:
            stop.set()
        return original(make_session, settings, storage=storage, kinds=kinds)

    monkeypatch.setattr(worker, "run_once", watched)
    worker.run_forever(db_sessionmaker, worker_settings.model_copy(update={"worker_poll_seconds": 0.01}), stop)
    assert taken == [worker.KINDS, ("linking",), ("linking",), ("linking",)]
    assert read_room(client, wookyung, full_room)["status"] == "reviewing"
    assert capture(client, wookyung, shot_id)["status"] == "queued"


def test_worker_takes_captures_again_after_pause(
    client, wookyung, worker_settings, storage, db_sessionmaker, monkeypatch  # noqa: F811
):
    shot_id = send_text(client, wookyung).json()["shot_id"]
    monkeypatch.setattr(worker, "SHOT_PAUSE_SECONDS", 0.05)
    errors = [ShotAnalyzerUnavailable()]

    def analyzer(_capture):
        if errors:
            raise errors.pop()
        return ShotResult("별빛 빵집", None, None, None, 0.1)

    monkeypatch.setattr(shot_analysis, "get_shot_analyzer", lambda _: analyzer)
    settings = worker_settings.model_copy(update={"worker_poll_seconds": 0.01, "worker_idle_exit_seconds": 1})
    worker.run_forever(db_sessionmaker, settings, threading.Event())
    assert capture(client, wookyung, shot_id)["status"] == "done"
