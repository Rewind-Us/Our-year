"""꺼져 있는 분석 워커 켜기 (KAN-47).

운영(Fly.io)은 비용을 줄이려고 워커를 필요할 때만 켜요.
- API 서버가 분석 작업을 줄(jobs)에 넣으면 응답 뒤 wake_worker()로 꺼진 워커 기계를 켜요.
- 곧 잇기 분석이 올 것 같으면 prewarm_worker()로 1대만 미리 켜서 모델을 불러 둬요(KAN-101, KAN-142).
- 워커는 줄이 WORKER_IDLE_EXIT_SECONDS 동안 비면 스스로 끝나요(app/worker.py). 기계도 같이 멈춰요.

워커는 바깥에서 들어오는 요청이 없어서 Fly가 알아서 켜 주지 못해요. 그래서 API 서버가 Fly Machines API로 켜요.
FLY_WORKER_APP과 FLY_API_TOKEN이 비어 있으면(로컬 개발, 테스트, 항상 켜 두는 운영) 아무것도 하지 않아요.
"""

import logging
import threading
import time
from typing import Protocol

import httpx

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

MACHINES_API = "https://api.machines.dev/v1"
# 멈춰 있어서 켜야 하는 기계 상태
_STOPPED_STATES = {"stopped", "suspended"}
# 이미 켜졌거나 켜지는 중인 기계 상태
_RUNNING_STATES = {"started", "starting"}


class WorkerWaker(Protocol):
    def wake(self) -> int:
        """꺼진 워커 기계를 모두 켜고, 켠 기계 수를 돌려줘요."""

    def prewarm(self) -> int:
        """켜진 기계가 하나도 없으면 1대만 켜고, 켠 기계 수를 돌려줘요."""


class NoopWorkerWaker:
    def wake(self) -> int:
        return 0

    def prewarm(self) -> int:
        return 0


class FlyWorkerWaker:
    def __init__(self, app_name: str, token: str, *, client: httpx.Client | None = None, min_interval: float = 5.0):
        self.app_name = app_name
        # fly tokens create로 만든 토큰은 "FlyV1 fm2_..."처럼 방식 이름이 붙어 있어요. 아니면 Bearer로 보내요.
        auth = token if token.startswith("FlyV1 ") else f"Bearer {token}"
        self.client = client or httpx.Client(base_url=MACHINES_API, timeout=10.0)
        self.headers = {"Authorization": auth}
        # 캡처를 여러 장 올리면 작업이 연달아 생겨요. 몇 초 안에 다시 부르면 건너뛰어요.
        self.min_interval = min_interval
        self._last_wake = float("-inf")
        self._last_prewarm = float("-inf")
        self._lock = threading.Lock()

    def wake(self) -> int:
        with self._lock:
            now = time.monotonic()
            if now - self._last_wake < self.min_interval:
                return 0
            self._last_wake = now
        return self._start([m for m in self._machines() if m.get("state") in _STOPPED_STATES])

    def prewarm(self) -> int:
        # 방금 prewarm이 1대를 켰어도 wake는 나머지를 켜야 해서 시각을 따로 기억해요.
        with self._lock:
            now = time.monotonic()
            if now - max(self._last_wake, self._last_prewarm) < self.min_interval:
                return 0
            self._last_prewarm = now
        machines = self._machines()
        if any(m.get("state") in _RUNNING_STATES for m in machines):
            return 0
        return self._start([m for m in machines if m.get("state") in _STOPPED_STATES][:1])

    def _machines(self) -> list[dict]:
        response = self.client.get(f"/apps/{self.app_name}/machines", headers=self.headers)
        response.raise_for_status()
        return response.json()

    def _start(self, machines: list[dict]) -> int:
        for machine in machines:
            start = self.client.post(f"/apps/{self.app_name}/machines/{machine['id']}/start", headers=self.headers)
            start.raise_for_status()
        if machines:
            logger.info("분석 워커 기계 %d대를 켰어요.", len(machines))
        return len(machines)


_override: WorkerWaker | None = None
_default: WorkerWaker | None = None


def set_worker_waker_override(waker: WorkerWaker | None) -> None:
    """테스트에서 가짜 깨우기로 바꿔요. None이면 원래대로."""
    global _override
    _override = waker


def get_worker_waker(settings: Settings | None = None) -> WorkerWaker:
    global _default
    if _override is not None:
        return _override
    if _default is None:
        settings = settings or get_settings()
        if settings.fly_worker_app and settings.fly_api_token:
            _default = FlyWorkerWaker(settings.fly_worker_app, settings.fly_api_token.get_secret_value())
        else:
            _default = NoopWorkerWaker()
    return _default


def wake_worker() -> None:
    """응답 뒤(BackgroundTasks)에 불러요. 실패해도 요청에는 영향이 없어요.

    못 켜도 작업은 줄에 남아 있어서, 다음 작업이 들어오거나 방을 다시 볼 때 또 켜요.
    """
    try:
        get_worker_waker().wake()
    except Exception:
        logger.exception("분석 워커를 켜지 못했어요")


def prewarm_worker() -> None:
    """곧 잇기 분석이 올 것 같을 때 응답 뒤에 불러요. 실패해도 작업이 생길 때 wake_worker가 다시 켜요."""
    try:
        get_worker_waker().prewarm()
    except Exception:
        logger.exception("분석 워커를 미리 켜지 못했어요")
