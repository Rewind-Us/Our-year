"""분석 워커(KAN-43): jobs 줄에서 작업을 가져가 분석해요.

API 서버와 따로 띄워요. 모델(MegaLoc, KAN-44)은 워커에만 올라가서 API 서버는 가볍게 남아요.
LINKING_ENGINE=model이면 시작할 때 잇기 모델 v1을 불러 두고(app/linking.py), 아니면 가짜 분석으로 돌아요.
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
import threading
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.analysis import claim_next_job, run_analysis
from app.config import Settings, get_settings
from app.models import SHOT_JOB_KIND, Job
from app.shot_analysis import expire_stale_shot_jobs, run_shot_analysis
from app.storage import PhotoStorage

logger = logging.getLogger(__name__)

KINDS = ("linking", SHOT_JOB_KIND)


def run_once(
    make_session: Callable[[], Session], settings: Settings, *, storage: PhotoStorage | None = None
) -> bool:
    """작업 하나를 가져와 처리해요. 처리했으면 True, 줄이 비어 있으면 False."""
    with make_session() as session:
        expire_stale_shot_jobs(session, settings)
        job_id = claim_next_job(session, KINDS)
        if job_id is None:
            return False
        job = session.get(Job, job_id)
        if job is None:
            return False
        kind = job.kind
    logger.info("분석 작업 %s 시작", job_id)
    if kind == SHOT_JOB_KIND:
        run_shot_analysis(make_session, job_id, settings, storage)
    else:
        run_analysis(make_session, job_id, settings.target_year)
    logger.info("분석 작업 %s 끝", job_id)
    return True


def run_forever(make_session: Callable[[], Session], settings: Settings, stop: threading.Event) -> None:
    """stop이 켜질 때까지 작업을 처리해요. 줄이 비면 WORKER_POLL_SECONDS만큼 쉬어요."""
    while not stop.is_set():
        try:
            worked = run_once(make_session, settings)
        except Exception:
            # DB 연결이 잠깐 끊기는 등 작업 바깥의 오류. 워커는 멈추지 않고 잠시 뒤 다시 해요.
            logger.exception("작업을 가져오지 못했어요. 잠시 뒤 다시 해요.")
            worked = False
        if not worked:
            stop.wait(settings.worker_poll_seconds)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="올해 우리는 분석 워커")
    parser.add_argument("--once", action="store_true", help="작업을 하나만 처리하고 끝내요")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    from app.db import _cached_sessionmaker

    settings = get_settings()
    make_session = _cached_sessionmaker()  # DATABASE_URL이 비어 있으면 여기서 RuntimeError로 멈춰요.
    # LINKING_ENGINE=model이면 잇기 모델을 미리 불러요(KAN-44). 못 받거나 sha256이 다르면 작업을 가져가기 전에 멈춰요.
    from app.linking import preload

    preload(settings)
    if args.once:
        if not run_once(make_session, settings):
            logger.info("줄에 작업이 없어요.")
        return

    stop = threading.Event()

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


if __name__ == "__main__":
    main()
