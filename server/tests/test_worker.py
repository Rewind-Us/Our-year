"""분석 워커 테스트(KAN-43).

ANALYSIS_RUNNER=worker면 API 서버는 작업을 줄(jobs)에 넣기만 하고, 분석 워커가 가져가 처리해요.
워커가 여러 개여도 작업 하나는 한 번만 처리돼야 해요.

SQLite 테스트 DB는 SKIP LOCKED를 무시해서, 여기서는 "상태를 queued → processing으로 바꾸는 UPDATE가
성공한 쪽만 돌린다"는 규칙으로 중복 처리를 막는지 확인해요. 실제 PostgreSQL에서 여러 프로세스로 동시에
돌리는 확인은 PR 본문에 따로 적어요.
"""

import threading
import uuid

import pytest
from sqlalchemy import func, select

from app import analysis, worker
from app.config import Settings, get_settings
from app.models import Candidate, Job, Room
from tests.test_retry_reselect import both_submit, read_room


@pytest.fixture
def worker_mode(monkeypatch):
    """워커를 배포한 운영처럼 API 서버가 분석을 돌리지 않게 해요(conftest의 inline 설정을 덮어써요)."""
    monkeypatch.setenv("ANALYSIS_RUNNER", "worker")
    get_settings.cache_clear()
    yield Settings(_env_file=None)
    get_settings.cache_clear()


def jobs(db_sessionmaker):
    with db_sessionmaker() as session:
        return {job.id: job for job in session.scalars(select(Job))}


def candidate_count(db_sessionmaker, job_id):
    with db_sessionmaker() as session:
        return session.scalar(select(func.count()).select_from(Candidate).where(Candidate.job_id == job_id))


def add_queued_job(db_sessionmaker, room_id, kind="linking"):
    """같은 방에 대기 작업을 하나 더 넣어요(여러 방이 줄을 선 상황 흉내)."""
    job_id = str(uuid.uuid4())
    with db_sessionmaker() as session:
        room = session.get(Room, room_id)
        session.add(Job(id=job_id, room_id=room_id, round=room.round, kind=kind, status="queued"))
        session.commit()
    return job_id


def test_api_only_queues_job_in_worker_mode(client, full_room, wookyung, minji, storage, worker_mode, db_sessionmaker):
    job_id = both_submit(client, full_room, wookyung, minji)[2]["job_id"]

    assert read_room(client, wookyung, full_room)["status"] == "analyzing"
    assert client.get(f"/jobs/{job_id}", headers=minji).json()["status"] == "queued"
    assert candidate_count(db_sessionmaker, job_id) == 0


def test_worker_processes_job(client, full_room, wookyung, minji, storage, worker_mode, db_sessionmaker):
    job_id = both_submit(client, full_room, wookyung, minji)[2]["job_id"]

    assert worker.run_once(db_sessionmaker, worker_mode) is True

    assert client.get(f"/jobs/{job_id}", headers=minji).json()["status"] == "succeeded"
    assert read_room(client, wookyung, full_room)["status"] == "reviewing"
    assert candidate_count(db_sessionmaker, job_id) == 1
    assert worker.run_once(db_sessionmaker, worker_mode) is False  # 줄이 비었어요.


def test_two_workers_process_each_job_once(client, full_room, wookyung, minji, storage, worker_mode, db_sessionmaker):
    """워커 두 개가 번갈아 가져가도 작업마다 한 번씩만 처리돼요."""
    first = both_submit(client, full_room, wookyung, minji)[2]["job_id"]
    queued = [first] + [add_queued_job(db_sessionmaker, full_room["id"]) for _ in range(3)]
    ran: list[tuple[str, str]] = []
    real_run = analysis.run_analysis

    def recording_run(make_session, job_id, target_year=None):
        ran.append((current, job_id))
        real_run(make_session, job_id, target_year)

    worker.run_analysis = recording_run
    try:
        idle = set()
        while len(idle) < 2:
            for current in ("A", "B"):
                if not worker.run_once(db_sessionmaker, worker_mode):
                    idle.add(current)
    finally:
        worker.run_analysis = real_run

    assert sorted(job_id for _, job_id in ran) == sorted(queued)  # 4개 모두, 한 번씩
    assert {name for name, _ in ran} == {"A", "B"}  # 두 워커가 나눠 처리
    assert all(job.status == "succeeded" for job in jobs(db_sessionmaker).values())
    assert all(candidate_count(db_sessionmaker, job_id) == 1 for job_id in queued)


def test_claim_succeeds_only_once(client, full_room, wookyung, minji, storage, worker_mode, db_sessionmaker):
    """같은 작업을 두 워커가 동시에 고른 경우: queued → processing UPDATE가 먼저 성공한 쪽만 가져가요."""
    job_id = both_submit(client, full_room, wookyung, minji)[2]["job_id"]

    with db_sessionmaker() as first, db_sessionmaker() as second:
        assert analysis.claim_job(first, job_id) is True
        assert analysis.claim_job(second, job_id) is False

    job = jobs(db_sessionmaker)[job_id]
    assert job.status == "processing"
    assert job.started_at is not None


def test_worker_skips_job_another_worker_holds(
    client, full_room, wookyung, minji, storage, worker_mode, db_sessionmaker
):
    job_id = both_submit(client, full_room, wookyung, minji)[2]["job_id"]
    with db_sessionmaker() as session:
        assert analysis.claim_job(session, job_id) is True  # 다른 워커가 이미 가져가 분석 중

    assert worker.run_once(db_sessionmaker, worker_mode) is False
    assert candidate_count(db_sessionmaker, job_id) == 0


def test_worker_takes_oldest_job_first(client, full_room, wookyung, minji, storage, worker_mode, db_sessionmaker):
    first = both_submit(client, full_room, wookyung, minji)[2]["job_id"]
    later = add_queued_job(db_sessionmaker, full_room["id"])

    with db_sessionmaker() as session:
        assert analysis.claim_next_job(session) == first
    with db_sessionmaker() as session:
        assert analysis.claim_next_job(session) == later


def test_worker_leaves_other_kinds(client, full_room, wookyung, minji, storage, worker_mode, db_sessionmaker):
    """캡처 분석(shots) 작업은 잇기 워커가 가져가지 않아요. 캡처 분석을 붙일 때 KINDS에 더해요."""
    shots = add_queued_job(db_sessionmaker, full_room["id"], kind="shots")

    assert worker.run_once(db_sessionmaker, worker_mode) is False
    assert jobs(db_sessionmaker)[shots].status == "queued"


def test_analysis_error_marks_job_failed(
    client, full_room, wookyung, minji, storage, worker_mode, db_sessionmaker, monkeypatch
):
    job_id = both_submit(client, full_room, wookyung, minji)[2]["job_id"]

    def broken(_photos):
        raise RuntimeError("모델 오류")

    monkeypatch.setattr(analysis, "find_fake_candidates", broken)
    assert worker.run_once(db_sessionmaker, worker_mode) is True

    job = client.get(f"/jobs/{job_id}", headers=minji).json()
    assert job["status"] == "failed"
    assert job["error"] == {"code": "analysis_error", "retryable": True}
    assert read_room(client, wookyung, full_room)["status"] == "analysis_failed"


def test_run_forever_keeps_going_after_error_and_stops(worker_mode, db_sessionmaker, monkeypatch):
    """작업 바깥의 오류(DB 끊김 등)가 나도 워커는 멈추지 않고, 멈춤 신호를 받으면 끝나요."""
    stop = threading.Event()
    calls = []

    def flaky(make_session, settings, **_options):
        calls.append(1)
        if len(calls) == 1:
            raise ConnectionError("DB 연결 끊김")
        if len(calls) == 3:
            stop.set()
        return True

    monkeypatch.setattr(worker, "run_once", flaky)
    fast = Settings(_env_file=None, worker_poll_seconds=0.01)
    worker.run_forever(db_sessionmaker, fast, stop)

    assert len(calls) == 3


def test_inline_mode_still_runs_without_worker(client, full_room, wookyung, minji, storage):
    """ANALYSIS_RUNNER=inline(워커 배포 전 기본값)이면 워커 없이도 응답 뒤 바로 분석돼요."""
    both_submit(client, full_room, wookyung, minji)

    assert read_room(client, wookyung, full_room)["status"] == "reviewing"


def test_background_preload_does_not_block_and_stops_on_failure():
    """KAN-100: 잇기 모델은 뒤에서 불러요. 불러오는 동안 바로 돌아오고, 실패하면 워커를 멈추게 해요."""
    release = threading.Event()
    stop = threading.Event()
    calls = []

    def slow_load():
        calls.append("start")
        release.wait(5)

    failed = worker.start_background_preload(slow_load, stop)
    assert not stop.is_set() and not failed.is_set()  # 불러오기를 기다리지 않고 바로 돌아와요.
    release.set()

    def broken_load():
        raise RuntimeError("sha256이 달라요")

    stop2 = threading.Event()
    failed2 = worker.start_background_preload(broken_load, stop2)
    assert stop2.wait(5) and failed2.is_set()
    assert calls == ["start"]
