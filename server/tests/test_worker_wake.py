"""꺼진 분석 워커 켜기와 워커 스스로 끝내기 (KAN-47, 필요할 때만 켜는 운영)."""

import threading
from datetime import timedelta

import httpx
import pytest

from app import worker, worker_wake
from app.analysis import utc_now
from app.config import Settings, get_settings
from sqlalchemy import select

from app.models import SHOT_JOB_KIND, Job, Room
from tests.test_retry_reselect import both_submit, read_room
from tests.test_shots import upload

pytestmark = pytest.mark.usefixtures("storage")


class CountingWaker:
    def __init__(self):
        self.calls = 0
        self.prewarms = 0

    def wake(self) -> int:
        self.calls += 1
        return 1

    def prewarm(self) -> int:
        self.prewarms += 1
        return 1


@pytest.fixture
def waker():
    fake = CountingWaker()
    worker_wake.set_worker_waker_override(fake)
    yield fake
    worker_wake.set_worker_waker_override(None)


@pytest.fixture
def worker_mode(monkeypatch):
    monkeypatch.setenv("ANALYSIS_RUNNER", "worker")
    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()


def fly_api(machines, seen):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path, request.headers["authorization"]))
        if request.method == "GET":
            return httpx.Response(200, json=machines)
        return httpx.Response(200, json={"ok": True})

    return httpx.Client(base_url=worker_wake.MACHINES_API, transport=httpx.MockTransport(handler))


def test_fly_waker_starts_only_stopped_machines():
    seen = []
    machines = [{"id": "m1", "state": "stopped"}, {"id": "m2", "state": "started"}, {"id": "m3", "state": "suspended"}]
    waker = worker_wake.FlyWorkerWaker("our-year-worker", "abc", client=fly_api(machines, seen))

    assert waker.wake() == 2
    assert [(m, p) for m, p, _ in seen] == [
        ("GET", "/v1/apps/our-year-worker/machines"),
        ("POST", "/v1/apps/our-year-worker/machines/m1/start"),
        ("POST", "/v1/apps/our-year-worker/machines/m3/start"),
    ]
    assert seen[0][2] == "Bearer abc"


def test_fly_waker_keeps_flyv1_token_and_skips_quick_repeat():
    seen = []
    waker = worker_wake.FlyWorkerWaker("w", "FlyV1 fm2_x", client=fly_api([{"id": "m1", "state": "stopped"}], seen))

    assert waker.wake() == 1
    assert waker.wake() == 0  # 캡처를 연달아 올려도 몇 초 안에는 한 번만 불러요.
    assert len(seen) == 2 and seen[0][2] == "FlyV1 fm2_x"


@pytest.mark.parametrize(
    ("states", "started"),
    [
        (["stopped", "stopped", "stopped"], ["m0"]),  # 1대만 켜요.
        (["stopped", "started", "stopped"], []),  # 켜진 워커가 있으면 그대로 둬요.
        (["starting", "stopped"], []),
        (["destroyed", "suspended"], ["m1"]),
    ],
)
def test_prewarm_starts_one_machine_only_when_none_is_running(states, started):
    seen = []
    machines = [{"id": f"m{i}", "state": state} for i, state in enumerate(states)]
    waker = worker_wake.FlyWorkerWaker("w", "abc", client=fly_api(machines, seen))

    assert waker.prewarm() == len(started)
    assert [p for m, p, _ in seen if m == "POST"] == [f"/v1/apps/w/machines/{m}/start" for m in started]
    assert waker.prewarm() == 0
    assert sum(m == "GET" for m, _, _ in seen) == 1  # 몇 초 안에 다시 부르면 Fly에 묻지 않아요.


def test_wake_right_after_prewarm_still_starts_the_rest():
    machines = [{"id": "m1", "state": "stopped"}, {"id": "m2", "state": "stopped"}]
    waker = worker_wake.FlyWorkerWaker("w", "abc", client=fly_api(machines, []))

    assert waker.prewarm() == 1
    machines[0]["state"] = "starting"
    assert waker.wake() == 1
    assert waker.prewarm() == 0


def test_waker_is_chosen_by_fly_settings(monkeypatch):
    monkeypatch.setattr(worker_wake, "_default", None)
    assert isinstance(worker_wake.get_worker_waker(Settings(_env_file=None)), worker_wake.NoopWorkerWaker)

    monkeypatch.setattr(worker_wake, "_default", None)
    settings = Settings(_env_file=None, fly_worker_app="our-year-worker", fly_api_token="t")
    assert isinstance(worker_wake.get_worker_waker(settings), worker_wake.FlyWorkerWaker)


def test_wake_failure_does_not_raise():
    class Broken:
        def wake(self):
            raise httpx.ConnectError("down")

        prewarm = wake

    worker_wake.set_worker_waker_override(Broken())
    try:
        worker_wake.wake_worker()  # 로그만 남기고 넘어가요.
        worker_wake.prewarm_worker()
    finally:
        worker_wake.set_worker_waker_override(None)


def test_submit_in_worker_mode_wakes_worker(client, full_room, wookyung, minji, worker_mode, waker):
    _, _, room = both_submit(client, full_room, wookyung, minji)

    assert room["status"] == "analyzing"
    # 각자 첫 사진을 올릴 때, 첫 사람이 제출할 때 1대를 미리 켜고(KAN-101), 두 번째 제출로 작업이 생길 때 모두 켜요.
    assert waker.prewarms == 3
    assert waker.calls == 1


def test_inline_mode_does_not_wake(client, full_room, wookyung, minji, waker):
    both_submit(client, full_room, wookyung, minji)
    assert waker.calls == waker.prewarms == 0


def test_capture_upload_in_worker_mode_wakes_worker(client, wookyung, worker_mode, waker):
    assert upload(client, wookyung).status_code == 201
    assert waker.calls == 1


def test_reading_room_wakes_again_when_job_waits_long(
    client, full_room, wookyung, minji, worker_mode, waker, db_sessionmaker
):
    both_submit(client, full_room, wookyung, minji)
    waker.calls = 0
    read_room(client, wookyung, full_room)
    assert waker.calls == 0  # 방금 만든 작업은 다시 켜지 않아요.

    with db_sessionmaker() as session:
        job = session.get(Job, session.get(Room, full_room["id"]).job_id)
        job.created_at = utc_now() - timedelta(seconds=45)
        session.commit()
    assert read_room(client, wookyung, full_room)["status"] == "analyzing"
    assert waker.calls == 1


def test_listing_shots_wakes_again_when_shot_job_waits_long(client, wookyung, worker_mode, waker, db_sessionmaker):
    assert upload(client, wookyung).status_code == 201
    assert client.get("/shots", headers=wookyung).status_code == 200
    assert waker.calls == 1  # 방금 올린 캡처의 작업은 다시 켜지 않아요.

    with db_sessionmaker() as session:
        job = session.scalars(select(Job).where(Job.kind == SHOT_JOB_KIND)).one()
        job.created_at = utc_now() - timedelta(seconds=45)
        session.commit()
    assert client.get("/shots", headers=wookyung).status_code == 200
    assert waker.calls == 2


def test_listing_shots_in_inline_mode_does_not_wake(client, wookyung, waker):
    assert client.get("/shots", headers=wookyung).status_code == 200
    assert waker.calls == 0


def test_worker_exits_after_idle_time(db_sessionmaker):
    settings = Settings(_env_file=None, analysis_runner="worker", worker_poll_seconds=0.05, worker_idle_exit_seconds=1)
    done = threading.Event()

    def run():
        worker.run_forever(db_sessionmaker, settings, threading.Event())
        done.set()

    threading.Thread(target=run, daemon=True).start()
    assert done.wait(5), "줄이 비면 1초 뒤 끝나야 해요"


def test_worker_keeps_running_when_idle_exit_is_off(db_sessionmaker):
    settings = Settings(_env_file=None, analysis_runner="worker", worker_poll_seconds=0.05)
    stop, done = threading.Event(), threading.Event()

    def run():
        worker.run_forever(db_sessionmaker, settings, stop)
        done.set()

    threading.Thread(target=run, daemon=True).start()
    assert not done.wait(1.5)
    stop.set()
    assert done.wait(5)


def test_first_photo_and_first_submit_prewarm_worker(client, full_room, wookyung, worker_mode, waker):
    """KAN-101: 잇기 사진을 올리기 시작할 때와 첫 사람이 제출할 때 워커를 미리 켜서 모델을 불러 둬요."""
    from tests.test_photos import submit, upload_many

    ids = upload_many(client, wookyung, full_room, ["2026-03-01T10:00:00+09:00", "2026-03-01T10:05:00+09:00"])
    assert waker.prewarms == 1  # 두 번째 사진에서는 다시 켜지 않아요.
    submit(client, wookyung, full_room, ids)
    assert waker.prewarms == 2
    assert waker.calls == 0


def test_opening_room_prewarms_only_for_the_last_person(
    client, full_room, wookyung, minji, worker_mode, waker
):
    """KAN-142: 친구가 이미 낸 방을 마지막 사람이 열면, 사진을 고르는 동안 모델을 불러 둬요."""
    from tests.test_photos import submit, upload_many

    read_room(client, minji, full_room)
    assert waker.prewarms == 0  # 아직 아무도 안 냈어요.

    submit(client, wookyung, full_room, upload_many(client, wookyung, full_room, ["2026-03-01T10:00:00+09:00"]))
    waker.prewarms = 0
    read_room(client, wookyung, full_room)
    assert waker.prewarms == 0  # 낸 사람이 기다리며 여는 건 켜지 않아요.
    read_room(client, minji, full_room)
    assert waker.prewarms == 1
    assert waker.calls == 0


def test_opening_room_in_inline_mode_does_not_prewarm(client, full_room, wookyung, minji, waker):
    from tests.test_photos import submit, upload_many

    submit(client, wookyung, full_room, upload_many(client, wookyung, full_room, ["2026-03-01T10:00:00+09:00"]))
    read_room(client, minji, full_room)
    assert waker.prewarms == 0
