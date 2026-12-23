"""한 장씩 캡처를 분석해 jobs와 shots에 결과를 함께 저장해요."""

import logging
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
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.analysis import as_utc, claim_job, fail_job, job_expired
from app.config import Settings
from app.models import SHOT_JOB_KIND, Job, Shot, ShotActionType, utc_now
from app.shot_categories import CATALOG
from app.shot_model.files import ShotModelNotConfigured
from app.image_resize import compact_jpeg
from app.storage import PhotoStorage, StorageError, get_photo_storage

logger = logging.getLogger(__name__)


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


MOCK_RESULTS = (
    ShotResult("별빛 빵집", "빵 맛보기", "EAT", "food", 0.10, ("별빛 빵집", "소금빵", "성수동 빵집 지도")),
    ShotResult(None, "전시 보기", "WATCH", "culture", 0.12),
    ShotResult(None, None, None, None, 0.15),
    ShotResult("가상 지도", None, None, "other", 0.38),
)


COMPACT_SUFFIX = ".compact.jpg"


def mock_analyzer(capture: ShotInput) -> ShotResult:
    """파일 바이트나 글자가 같으면 같은 가상 결과를 돌려줘요."""
    data = capture.image if capture.ocr is None else "\n".join(line["t"] for line in capture.ocr["lines"]).encode()
    variant = sha256(data).digest()[0] % len(MOCK_RESULTS)
    return MOCK_RESULTS[variant]


def model_analyzer(capture: ShotInput, model_dir: Path | None, version: str = "final-ens-v1") -> ShotResult:
    """캡처 모델(app/shot_model, KAN-60)로 분석해요. version은 SHOT_MODEL_VERSION(KAN-124, KAN-130)이에요."""
    if model_dir is None:
        raise ShotAnalysisError("shot_model_not_configured")
    try:
        # torch, transformers, rapidocr는 워커에만 설치해서 쓸 때 불러와요.
        from app.shot_model.pipeline import get_pipeline

        pipeline = get_pipeline(model_dir, version)
    except (ImportError, ShotModelNotConfigured) as exc:
        logger.error("캡처 모델을 불러오지 못했어요: %s", exc)
        raise ShotAnalysisError("shot_model_not_configured") from exc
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


def expire_stale_shot_jobs(
    session: Session, settings: Settings, *, user_id: str | None = None, shot_id: str | None = None
) -> None:
    """대기 및 분석 제한을 넘긴 작업과 캡처를 함께 실패로 바꿔요."""
    now = utc_now()
    queue_cutoff = now - timedelta(seconds=settings.analysis_queue_timeout_seconds)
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
        if shot is not None:
            _finish_failed(job, shot, "analysis_timeout", now)
    if jobs:
        session.commit()


def error_location(exc: BaseException, depth: int = 4) -> str:
    """예외가 난 곳에 가까운 프레임 몇 개를 "파일:줄 함수" 꼴로 돌려줘요. 예외 메시지와 변수 값은 넣지 않아요."""
    frames = traceback.extract_tb(exc.__traceback__)[-depth:]
    return " < ".join(f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in reversed(frames)) or "?"


def run_shot_analysis(
    make_session: Callable[[], Session], job_id: str, settings: Settings, storage: PhotoStorage | None = None
) -> None:
    with make_session() as session:
        row = session.execute(
            select(Shot.storage_path, Shot.content_type, Shot.saved_at, Shot.ocr)
            .join(Job, Job.shot_id == Shot.id)
            .where(Job.id == job_id, Job.status == "processing")
        ).one_or_none()
    if row is None:
        return

    result = None
    compact_path = None
    error_code = "analysis_error"
    try:
        analyzer = get_shot_analyzer(settings)
        data = None
        if row.storage_path is not None:
            if storage is None:
                storage = get_photo_storage(settings)
            data = storage.download(row.storage_path)
        elif row.ocr is None:
            raise ShotAnalysisError("analysis_error")
        analyzed = analyzer(ShotInput(data, row.content_type, as_utc(row.saved_at), row.ocr))
        if not 0 <= analyzed.p_skip <= 1 or analyzed.action_type not in (*get_args(ShotActionType), None):
            raise ShotAnalysisError("analysis_error")
        result = analyzed
        if data is not None:
            compact_path = _store_compact(storage, row.storage_path, data, settings)
    except ShotAnalysisError as exc:
        error_code = exc.code
    except (StorageError, HTTPException):
        error_code = "storage_unavailable"
    except Exception as exc:
        # 분석기의 예외 메시지에는 캡처 속 글자가 들어갈 수 있어 메시지는 남기지 않아요.
        # 원인을 찾을 수 있게 예외 종류와 일어난 위치(파일:줄 함수)만 기록해요.
        logger.warning("캡처 분석 작업 %s 실패: %s at %s", job_id, type(exc).__name__, error_location(exc))

    replaced = None
    with make_session() as session:
        job = session.get(Job, job_id, with_for_update=True)
        shot = session.get(Shot, job.shot_id, with_for_update=True) if job is not None else None
        if job is None or job.status != "processing" or shot is None:
            _delete_quietly(storage, compact_path)
            return
        now = utc_now()
        if job_expired(job, now, settings.analysis_timeout_seconds, settings.analysis_queue_timeout_seconds):
            _finish_failed(job, shot, "analysis_timeout", now)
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
            if compact_path is not None and shot.storage_path == row.storage_path:
                replaced, shot.storage_path, shot.content_type = shot.storage_path, compact_path, "image/jpeg"
                compact_path = None
        session.commit()
    # 줄인 그림으로 바꿨으면 원본을, 못 바꿨으면(시간 초과, 실패) 줄인 그림을 지워요.
    _delete_quietly(storage, replaced or compact_path)


def _store_compact(storage: PhotoStorage, path: str, data: bytes, settings: Settings) -> str | None:
    """분석이 끝난 캡처를 보관용 JPEG로 줄여 옆 경로에 올려요(KAN-134). 못 하면 None이고 원본을 그대로 둬요."""
    if path.endswith(COMPACT_SUFFIX):
        return None
    compact = compact_jpeg(data, settings.shot_stored_max_edge, settings.shot_stored_quality)
    if compact is None:
        return None
    compact_path = f"{path}{COMPACT_SUFFIX}"
    try:
        storage.upload(compact_path, compact, "image/jpeg")
    except StorageError:
        logger.info("줄인 캡처를 올리지 못해 원본을 그대로 둬요.")
        return None
    return compact_path


def _delete_quietly(storage: PhotoStorage | None, path: str | None) -> None:
    if storage is None or path is None:
        return
    try:
        storage.delete(path)
    except StorageError:
        logger.info("캡처 파일 하나를 지우지 못했어요. 저장소에 남아요.")


def run_inline(
    make_session: Callable[[], Session], job_id: str, settings: Settings, storage: PhotoStorage | None = None
) -> None:
    with make_session() as session:
        if not claim_job(session, job_id):
            return
    run_shot_analysis(make_session, job_id, settings, storage)
