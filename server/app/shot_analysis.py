"""한 장씩 캡처를 분석해 jobs와 shots에 결과를 함께 저장해요."""

import logging
import time
import traceback
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial
from hashlib import sha256
from pathlib import Path
from typing import Protocol, get_args

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from app import monitoring
from app.analysis import as_utc, claim_job, fail_job
from app.config import Settings
from app.models import SHOT_JOB_KIND, Job, Shot, ShotActionType, utc_now
from app.shot_categories import CATALOG
from app.storage import PhotoStorage, StorageError, StorageNotFound, get_photo_storage

logger = logging.getLogger(__name__)

# 캡처 한 장에 만드는 작업 수 한도(처음 한 번 + 저절로 다시 두 번). 사용자가 누른 다시 분석도 함께 세요(KAN-141).
SHOT_JOB_LIMIT = 3
# 저장소가 잠깐 끊겼을 때 파일을 다시 받기까지 기다리는 시간(초)
DOWNLOAD_RETRY_WAITS = (1.0, 3.0)


@dataclass(frozen=True)
class ShotInput:
    """image와 ocr 중 하나만 있어요. ocr은 아이폰이 읽은 글자예요(KAN-128)"""

    image: bytes | None
    content_type: str | None
    saved_at: datetime
    ocr: dict | None = None


@dataclass(frozen=True)
class ShotResult:
    target: str | None
    activity: str | None
    action_type: ShotActionType | None
    category_id: str | None
    p_skip: float
    # 제목 후보(점수순, 최대 3개). target이 있으면 맨 앞에 두어요.
    title_candidates: tuple[str, ...] = ()


class ShotAnalyzer(Protocol):
    def __call__(self, capture: ShotInput) -> ShotResult: ...


class ShotAnalysisError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class ShotAnalyzerUnavailable(Exception):
    """분석기를 준비하지 못했어요(모델 파일, 패키지 문제). 캡처 탓이 아니라서 캡처를 실패로 끝내지 않아요(KAN-141)."""


MOCK_RESULTS = (
    ShotResult("별빛 빵집", "빵 맛보기", "EAT", "food", 0.10, ("별빛 빵집", "소금빵", "성수동 빵집 지도")),
    ShotResult(None, "전시 보기", "WATCH", "culture", 0.12),
    ShotResult(None, None, None, None, 0.15),
    ShotResult("가상 지도", None, None, "other", 0.38),
)


def mock_analyzer(capture: ShotInput) -> ShotResult:
    """파일 바이트나 글자가 같으면 같은 가상 결과를 돌려줘요."""
    data = capture.image if capture.ocr is None else "\n".join(line["t"] for line in capture.ocr["lines"]).encode()
    variant = sha256(data).digest()[0] % len(MOCK_RESULTS)
    return MOCK_RESULTS[variant]


def model_analyzer(capture: ShotInput, model_dir: Path | None, version: str = "final-ens-v1") -> ShotResult:
    """캡처 모델(app/shot_model, KAN-60)로 분석해요. version은 SHOT_MODEL_VERSION(KAN-124, KAN-130)이에요."""
    if model_dir is None:
        logger.error("캡처 모델 폴더(SHOT_MODEL_DIR)가 비어 있어요.")
        raise ShotAnalyzerUnavailable
    try:
        # torch, transformers, rapidocr는 워커에만 설치해서 쓸 때 불러와요.
        from app.shot_model.pipeline import get_pipeline

        pipeline = get_pipeline(model_dir, version)
    except Exception as exc:
        # 어떤 이유든 모델을 못 불러오면 모든 캡처가 실패해요. 12/12에는 OCR 모델 파일이 빠져 한 시간 동안 전부 실패했어요.
        logger.error("캡처 모델을 불러오지 못했어요: %s: %s at %s", type(exc).__name__, exc, error_location(exc))
        raise ShotAnalyzerUnavailable from exc
    found = pipeline(capture.image) if capture.ocr is None else pipeline.predict_vision(capture.ocr)
    return ShotResult(
        target=found.target,
        activity=found.activity,
        action_type=found.action_type,
        category_id=found.category_id,
        p_skip=found.p_skip,
        title_candidates=found.title_candidates,
    )


def get_shot_analyzer(settings: Settings) -> ShotAnalyzer:
    if settings.shot_analyzer == "mock":
        return mock_analyzer
    return partial(model_analyzer, model_dir=settings.shot_model_dir, version=settings.shot_model_version)


def enqueue_shot_analysis(session: Session, shot_id: str) -> Job:
    job = Job(id=str(uuid.uuid4()), kind=SHOT_JOB_KIND, shot_id=shot_id, progress_done=0, progress_total=1)
    session.add(job)
    return job


def _finish_failed(job: Job, shot: Shot, code: str, now: datetime) -> None:
    fail_job(job, code, now)
    shot.status = "failed"
    shot.error_code = code
    shot.ocr = None


def _fail_or_requeue(session: Session, settings: Settings, job: Job, shot: Shot, code: str, now: datetime) -> None:
    """캡처 탓이 아닌 실패(워커가 꺼짐, 저장소가 끊김)는 새 작업으로 다시 줄에 세워요. SHOT_JOB_LIMIT번째도 실패하면 실패예요.

    inline이면 줄에서 가져갈 워커가 없어서 바로 실패로 끝내요.
    """
    tried = session.scalar(select(func.count()).select_from(Job).where(Job.shot_id == shot.id))
    if settings.analysis_runner != "worker" or tried >= SHOT_JOB_LIMIT:
        _finish_failed(job, shot, code, now)
        return
    fail_job(job, code, now)
    session.flush()  # 캡처 하나에 살아 있는 작업은 하나뿐이라(jobs_active_shot_idx) 앞 작업을 먼저 끝내요.
    # 기다린 시간은 처음 올린 때부터 재요. 글자(ocr)는 다시 분석해야 하니 남겨 둬요.
    enqueue_shot_analysis(session, shot.id).created_at = job.created_at
    shot.status = "queued"
    shot.error_code = None
    logger.warning("캡처 분석 작업 %s가 %s로 끝나 다시 줄에 세웠어요(%d번째 시도).", job.id, code, tried + 1)


def expire_stale_shot_jobs(
    session: Session, settings: Settings, *, user_id: str | None = None, shot_id: str | None = None
) -> None:
    """멈춘 작업을 정리해요. 분석하다 멈춘 캡처(워커가 꺼짐)는 다시 줄에 세우고, 너무 오래 기다린 캡처는 실패로 바꿔요."""
    now = utc_now()
    queue_cutoff = now - timedelta(seconds=settings.shot_queue_timeout_seconds)
    analysis_cutoff = now - timedelta(seconds=settings.analysis_timeout_seconds)
    query = (
        select(Job)
        .where(
            Job.kind == SHOT_JOB_KIND,
            or_(
                and_(Job.status == "queued", Job.created_at <= queue_cutoff),
                and_(Job.status == "processing", Job.started_at <= analysis_cutoff),
                and_(Job.status == "processing", Job.started_at.is_(None), Job.created_at <= queue_cutoff),
            ),
        )
        .order_by(Job.id)
        .with_for_update(of=Job, skip_locked=True)
    )
    if user_id is not None:
        query = query.join(Shot, Shot.id == Job.shot_id).where(Shot.user_id == user_id)
    if shot_id is not None:
        query = query.where(Job.shot_id == shot_id)
    jobs = list(session.scalars(query))
    for job in jobs:
        shot = session.get(Shot, job.shot_id, with_for_update=True, populate_existing=True)
        if shot is None:
            continue
        if job.status == "processing" and as_utc(job.created_at) > queue_cutoff:
            _fail_or_requeue(session, settings, job, shot, "analysis_timeout", now)
        else:
            _finish_failed(job, shot, "analysis_timeout", now)
    if jobs:
        session.commit()


def error_location(exc: BaseException, depth: int = 4) -> str:
    """예외가 난 곳에 가까운 프레임 몇 개를 "파일:줄 함수" 꼴로 돌려줘요. 예외 메시지와 변수 값은 넣지 않아요."""
    frames = traceback.extract_tb(exc.__traceback__)[-depth:]
    return " < ".join(f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in reversed(frames)) or "?"


def _download(storage: PhotoStorage, path: str) -> bytes:
    """저장소가 잠깐 끊긴 것이면 조금 기다렸다 다시 받아요. 파일이 없으면 바로 StorageNotFound예요."""
    for wait in DOWNLOAD_RETRY_WAITS:
        try:
            return storage.download(path)
        except StorageNotFound:
            raise
        except StorageError:
            time.sleep(wait)
    return storage.download(path)


def _release(make_session: Callable[[], Session], job_id: str) -> None:
    """가져온 작업을 손대지 않은 상태로 줄에 돌려놔요. 시도한 횟수에도 넣지 않아요."""
    with make_session() as session:
        job = session.get(Job, job_id, with_for_update=True)
        shot = session.get(Shot, job.shot_id, with_for_update=True) if job is not None else None
        if job is None or job.status != "processing" or shot is None:
            return
        job.status, job.started_at = "queued", None
        shot.status = "queued"
        session.commit()


def run_shot_analysis(
    make_session: Callable[[], Session],
    job_id: str,
    settings: Settings,
    storage: PhotoStorage | None = None,
    *,
    release_if_unavailable: bool = False,
) -> None:
    """이미 가져온(processing) 캡처 작업을 돌려요.

    분석기를 준비하지 못했을 때 release_if_unavailable=True(워커)면 작업을 줄에 돌려놓고 ShotAnalyzerUnavailable을 내요.
    False(inline)면 다시 가져갈 워커가 없어서 shot_model_not_configured로 실패해요.
    """
    with make_session() as session:
        row = session.execute(
            select(Shot.storage_path, Shot.content_type, Shot.saved_at, Shot.ocr)
            .join(Job, Job.shot_id == Shot.id)
            .where(Job.id == job_id, Job.status == "processing")
        ).one_or_none()
    if row is None:
        return

    result = None
    error_code = "analysis_error"
    retryable = False
    try:
        analyzer = get_shot_analyzer(settings)
        data = None
        if row.storage_path is not None:
            if storage is None:
                storage = get_photo_storage(settings)
            data = _download(storage, row.storage_path)
        elif row.ocr is None:
            raise ShotAnalysisError("analysis_error")
        analyzed = analyzer(ShotInput(data, row.content_type, as_utc(row.saved_at), row.ocr))
        if not 0 <= analyzed.p_skip <= 1 or analyzed.action_type not in (*get_args(ShotActionType), None):
            raise ShotAnalysisError("analysis_error")
        result = analyzed
    except ShotAnalyzerUnavailable:
        if release_if_unavailable:
            _release(make_session, job_id)
            raise
        error_code = "shot_model_not_configured"
    except ShotAnalysisError as exc:
        error_code = exc.code
    except (StorageError, HTTPException) as exc:
        error_code = "storage_unavailable"
        retryable = not isinstance(exc, StorageNotFound)
        logger.warning("캡처 분석 작업 %s가 파일을 받지 못했어요: %s", job_id, type(exc).__name__)
        if retryable:  # 지워진 파일은 오류가 아니라 알리지 않아요.
            monitoring.capture(exc)
    except Exception as exc:
        # 분석기의 예외 메시지에는 캡처 속 글자가 들어갈 수 있어 메시지는 남기지 않아요.
        # 원인을 찾을 수 있게 예외 종류와 일어난 위치(파일:줄 함수)만 기록해요.
        logger.warning("캡처 분석 작업 %s 실패: %s at %s", job_id, type(exc).__name__, error_location(exc))
        monitoring.capture(exc)  # 메시지는 빼고 종류와 위치만 보내요(KAN-86).

    finished_path = None
    with make_session() as session:
        job = session.get(Job, job_id, with_for_update=True)
        shot = session.get(Shot, job.shot_id, with_for_update=True) if job is not None else None
        if job is None or job.status != "processing" or shot is None:
            return
        now = utc_now()
        # 오래 걸렸어도 아무도 이 작업을 정리하지 않았으면(processing) 나온 결과를 써요.
        if result is None and retryable:
            _fail_or_requeue(session, settings, job, shot, error_code, now)
        elif result is None:
            _finish_failed(job, shot, error_code, now)
        else:
            shot.apply_analysis_result(
                target=result.target,
                activity=result.activity,
                action_type=result.action_type,
                category_id=result.category_id,
                category_version=CATALOG.category_version,
                p_skip=result.p_skip,
                hide_threshold=settings.hide_threshold(),
                title_candidates=result.title_candidates,
                hide_without_title=settings.hide_without_title(),
            )
            shot.ocr = None  # 글자 원문은 분석에만 쓰고 남기지 않아요(KAN-128).
            job.status = "succeeded"
            job.progress_done = 1
            job.finished_at = now
            # 분석이 끝난 캡처 이미지는 남기지 않아요(KAN-140, 12/23 대흠 결정). 결과와 사진첩 ID(client_shot_id)만 남고,
            # 앱은 휴대폰 사진첩에서 그림을 불러와요. 실패한 캡처는 다시 분석할 때 필요해서 이미지를 남겨요.
            if not settings.shot_keep_image and shot.storage_path is not None:
                finished_path = shot.storage_path
            shot_id = shot.id
        session.commit()
    if storage is not None and finished_path is not None:
        _drop_image(make_session, storage, shot_id, finished_path)


def _drop_image(make_session: Callable[[], Session], storage: PhotoStorage, shot_id: str, path: str) -> None:
    """파일을 지운 다음에 DB의 경로를 비워요.

    순서가 반대면, 파일을 못 지웠을 때 DB가 모르는 파일이 남아 계정을 지워도 찾지 못해요(KAN-91).
    실패하면 경로가 남아서 계정 삭제나 scripts/drop_shot_images.py가 나중에 지워요.
    """
    try:
        storage.delete(path)
    except StorageError:
        logger.warning("분석이 끝난 캡처 파일을 지우지 못했어요. 경로를 남겨 둬요.")
        return
    with make_session() as session:
        session.execute(
            update(Shot)
            .where(Shot.id == shot_id, Shot.storage_path == path)
            .values(storage_path=None, content_type=None)
        )
        session.commit()


def run_inline(
    make_session: Callable[[], Session], job_id: str, settings: Settings, storage: PhotoStorage | None = None
) -> None:
    with make_session() as session:
        if not claim_job(session, job_id):
            return
    run_shot_analysis(make_session, job_id, settings, storage)
