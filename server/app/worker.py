"""분석 워커(KAN-43): jobs 줄에서 작업을 가져가 분석해요.

API 서버와 따로 띄워요. 모델(MegaLoc, KAN-44)은 워커에만 올라가서 API 서버는 가볍게 남아요.
LINKING_ENGINE=model이면 시작할 때 잇기 모델 v1을 뒤에서 불러 두고(app/linking.py, KAN-100), 아니면 가짜 분석으로 돌아요.
워커를 여러 개 띄워도 작업 하나는 한 워커만 가져가요(app/analysis.py claim_next_job).

    python -m app.worker           계속 돌면서 작업을 처리해요. Ctrl+C 또는 SIGTERM이면 지금 작업을 끝내고 멈춰요.
    python -m app.worker --once    줄에 있는 작업을 하나만 처리하고 끝나요(확인용).

설정은 API 서버와 같은 server/.env를 읽어요(DATABASE_URL, TARGET_YEAR, WORKER_POLL_SECONDS 등).
API 서버도 ANALYSIS_RUNNER=worker로 둬요(기본값은 워커 배포 전이라 inline). 둘 다 돌아도 작업은 한 번만 처리되지만,
모델이 API 서버에도 올라가 버려요.

잇기(linking)와 캡처(shot_analysis)가 같은 줄과 워커를 써요.
"""

import argparse
import logging
import signal
import sys
import threading
import time
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.analysis import claim_next_job, run_analysis
from app.config import Settings, get_settings
from app.models import SHOT_JOB_KIND, Job
from app.monitoring import init_monitoring
from app.shot_analysis import ShotAnalyzerUnavailable, expire_stale_shot_jobs, run_shot_analysis
from app.storage import PhotoStorage

logger = logging.getLogger(__name__)


def peak_memory_mb() -> float | None:
    """이 프로세스가 지금까지 쓴 최대 메모리(MB). 배포 기록(KAN-47)용이에요. 못 재면 None이에요."""
    if sys.platform == "win32":
        return _windows_peak_mb()
    try:
        import resource
    except ImportError:
        return None
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # 리눅스는 KB, 맥은 바이트로 알려 줘요.
    return peak / (1024 * 1024) if sys.platform == "darwin" else peak / 1024


def _windows_peak_mb() -> float | None:
    """Windows에는 resource 모듈이 없어서 GetProcessMemoryInfo의 최대 작업 집합(PeakWorkingSetSize)을 읽어요."""
    try:
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        get_info = kernel32.K32GetProcessMemoryInfo
        get_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        get_info.restype = wintypes.BOOL
        if not get_info(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            return None
        return counters.PeakWorkingSetSize / (1024 * 1024)
    except Exception:  # 측정은 기록용이라 실패해도 분석은 그대로 해요.
        return None


KINDS = ("linking", SHOT_JOB_KIND)
# 캡처 분석기를 준비하지 못했을 때 캡처 작업을 다시 가져가 보기까지 기다리는 시간(초). 그동안 잇기는 계속해요(KAN-141).
SHOT_PAUSE_SECONDS = 60.0


def run_once(
    make_session: Callable[[], Session],
    settings: Settings,
    *,
    storage: PhotoStorage | None = None,
    kinds: tuple[str, ...] = KINDS,
) -> bool:
    """작업 하나를 가져와 처리해요. 처리했으면 True, 줄이 비어 있으면 False.

    캡처 분석기를 준비하지 못하면 작업을 줄에 돌려놓고 ShotAnalyzerUnavailable을 내요.
    """
    with make_session() as session:
        expire_stale_shot_jobs(session, settings)
        job_id = claim_next_job(session, kinds)
        if job_id is None:
            return False
        job = session.get(Job, job_id)
        if job is None:
            return False
        kind = job.kind
    logger.info("분석 작업 %s 시작(%s)", job_id, kind)
    started = time.monotonic()
    if kind == SHOT_JOB_KIND:
        run_shot_analysis(make_session, job_id, settings, storage, release_if_unavailable=True)
    else:
        run_analysis(make_session, job_id, settings.target_year)
    # 처리 시간과 최대 메모리를 남겨요. 배포 뒤 방 하나 처리 기록(KAN-47 완료 기준)에 써요.
    peak = peak_memory_mb()
    logger.info(
        "분석 작업 %s 끝(%s, %.1f초, 최대 메모리 %s)",
        job_id,
        kind,
        time.monotonic() - started,
        f"{peak:.0f}MB" if peak is not None else "알 수 없음",
    )
    return True


def run_forever(make_session: Callable[[], Session], settings: Settings, stop: threading.Event) -> None:
    """stop이 켜질 때까지 작업을 처리해요. 줄이 비면 WORKER_POLL_SECONDS만큼 쉬어요."""
    last_work = time.monotonic()
    shots_paused_until = 0.0
    while not stop.is_set():
        paused = time.monotonic() < shots_paused_until
        try:
            worked = run_once(make_session, settings, kinds=("linking",) if paused else KINDS)
        except ShotAnalyzerUnavailable:
            # 여기서 계속 가져가면 줄에 있는 캡처가 모두 실패해요. 줄에 남겨 두면 고친 뒤 이어서 분석해요.
            logger.error("캡처 분석기를 준비하지 못해 캡처 작업을 줄에 남겨 둬요. %.0f초 뒤 다시 해요.", SHOT_PAUSE_SECONDS)
            shots_paused_until = time.monotonic() + SHOT_PAUSE_SECONDS
            worked = False
        except Exception:
            # DB 연결이 잠깐 끊기는 등 작업 바깥의 오류. 워커는 멈추지 않고 잠시 뒤 다시 해요.
            logger.exception("작업을 가져오지 못했어요. 잠시 뒤 다시 해요.")
            worked = False
        if worked:
            last_work = time.monotonic()
            continue
        # 필요할 때만 켜는 운영(KAN-47): 줄이 오래 비면 끝나요. API 서버가 다음 작업 때 다시 켜요.
        idle_exit = settings.worker_idle_exit_seconds
        if idle_exit and time.monotonic() - last_work >= idle_exit:
            logger.info("줄이 %d초 동안 비어 있어서 워커를 끝내요.", idle_exit)
            return
        stop.wait(settings.worker_poll_seconds)


def start_background_preload(load: Callable[[], None], stop: threading.Event) -> threading.Event:
    """load()를 뒤에서 돌려요. 실패하면 오류를 남기고 stop을 켜서 워커를 끝내요. 실패했는지 알려 주는 Event를 돌려줘요."""
    failed = threading.Event()

    def target() -> None:
        try:
            load()
        except Exception:
            logger.exception("잇기 모델을 불러오지 못했어요. 워커를 오류로 끝내요.")
            failed.set()
            stop.set()

    threading.Thread(target=target, name="linking-preload", daemon=True).start()
    return failed


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="올해 우리는 분석 워커")
    parser.add_argument("--once", action="store_true", help="작업을 하나만 처리하고 끝내요")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    from app.db import _cached_sessionmaker

    settings = get_settings()
    init_monitoring(settings, "worker")  # SENTRY_DSN이 있을 때만 켜져요(KAN-86).
    make_session = _cached_sessionmaker()  # DATABASE_URL이 비어 있으면 여기서 RuntimeError로 멈춰요.
    from app.linking import preload

    if args.once:
        # 확인용이라 모델을 먼저 다 불러요. 못 받거나 sha256이 다르면 작업을 가져가기 전에 멈춰요.
        preload(settings)
        if not run_once(make_session, settings):
            logger.info("줄에 작업이 없어요.")
        return

    stop = threading.Event()
    # LINKING_ENGINE=model이면 잇기 모델(KAN-44)을 뒤에서 불러요(KAN-100). 불러오는 데 약 70초 걸려서,
    # 그동안 캡처 분석은 바로 처리하고 잇기 작업만 모델 준비를 기다려요(app/linking.py get_linking_engine 잠금).
    preload_failed = start_background_preload(lambda: preload(settings), stop)

    def request_stop(signum, _frame):
        logger.info("멈춤 신호(%s)를 받았어요. 지금 작업을 끝내고 멈춰요.", signal.Signals(signum).name)
        stop.set()

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    logger.info(
        "분석 워커 시작(작업 종류 %s, 분석 %s, 쉬는 시간 %.1f초)",
        ", ".join(KINDS),
        settings.linking_engine,
        settings.worker_poll_seconds,
    )
    run_forever(make_session, settings, stop)
    logger.info("분석 워커 멈춤")
    if preload_failed.is_set():
        # 오류 종료라 Fly가 다시 켜요(fly.worker.toml restart on-failure).
        sys.exit(1)


if __name__ == "__main__":
    main()
