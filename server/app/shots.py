"""캡처 업로드, 조회, 사용자 수정과 분석 재시도 (KAN-57)."""

import base64
import logging
import uuid
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, field_validator
from sqlalchemy import and_, delete, func, or_, select, tuple_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.image_resize import shrink_image
from app.analysis import as_utc
from app.auth import CurrentUser, get_current_user
from app.config import Settings, get_settings
from app.db import get_session, get_sessionmaker
from app.me import onboarding_state
from app.models import (
    CLIENT_PHOTO_ID_MAX_LENGTH,
    SHOT_JOB_KIND,
    SHOT_TEXT_MAX_LENGTH,
    BucketItemShot,
    Job,
    Profile,
    Shot,
    ShotActionType,
    ShotDecision,
    ShotStatus,
    utc_now,
)
from app.photos import parse_captured_at, prepare_photo
from app.rooms import WAKE_AGAIN_AFTER_SECONDS, _error
from app.shot_analysis import enqueue_shot_analysis, expire_stale_shot_jobs, run_inline
from app.shot_categories import CATALOG
from app.storage import PhotoStorage, StorageError, get_photo_storage
from app.worker_wake import wake_worker

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/shots", tags=["shots"])

CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
SessionDep = Annotated[Session, Depends(get_session)]
SessionMakerDep = Annotated[sessionmaker[Session], Depends(get_sessionmaker)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
StorageDep = Annotated[PhotoStorage, Depends(get_photo_storage)]
# 한 캡처의 줄 수와 줄 길이 한도. 앱도 같은 값으로 잘라 보내요(app/src/shots/shotText.js).
SHOT_LINES_MAX = 1000
SHOT_LINE_MAX_LENGTH = 1000
# Vision 상자는 화면 밖으로 조금 나갈 수 있어서 0~1보다 넉넉히 받아요.
Coordinate = Annotated[float, Field(ge=-1, le=2, allow_inf_nan=False)]
UserText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=SHOT_TEXT_MAX_LENGTH)]


class ShotResponse(BaseModel):
    shot_id: str
    client_shot_id: str
    saved_at: datetime
    status: ShotStatus
    error_code: str | None
    created_at: datetime
    updated_at: datetime
    target: str | None
    activity: str | None
    action_type: ShotActionType | None
    category_id: str | None
    category_version: int
    p_skip: float | None
    model_hidden: bool
    title_candidates: list[str]
    user_title: str | None
    user_activity: str | None
    user_restored: bool
    decision: ShotDecision | None
    display_title: str | None
    hidden: bool
    preview_url: str | None  # 글자만 올린 캡처는 이미지가 없어서 null이에요(KAN-128).


class ShotLine(BaseModel):
    """글자 한 줄. 좌표는 화면 크기로 나눈 값이고 왼쪽 위가 (0, 0)이에요. 반올림하지 않은 값을 받아요.

    c는 Vision 신뢰도예요. 서버가 흐릿한 영문 줄을 버릴 때 써서(app/shot_model/lines.py is_noise) 꼭 있어야 해요.
    """

    t: Annotated[str, StringConstraints(max_length=SHOT_LINE_MAX_LENGTH)]
    x: Coordinate
    y: Coordinate
    w: Coordinate
    h: Coordinate
    c: Annotated[float, Field(ge=0, le=1)]

    @field_validator("t")
    @classmethod
    def _drop_nul(cls, value: str) -> str:
        return value.replace("\x00", "")  # PostgreSQL jsonb는 NUL 글자를 저장하지 못해요.


class ShotText(BaseModel):
    """아이폰이 캡처 한 장에서 읽은 글자. w, h는 캡처의 픽셀 크기예요."""

    w: Annotated[int, Field(ge=1, le=100_000)]
    h: Annotated[int, Field(ge=1, le=100_000)]
    lines: Annotated[list[ShotLine], Field(max_length=SHOT_LINES_MAX)]


class ShotTextUpload(BaseModel):
    client_shot_id: Annotated[str, StringConstraints(min_length=1, max_length=CLIENT_PHOTO_ID_MAX_LENGTH)]
    captured_at: str | None = None
    consent: StrictBool = False
    ocr: ShotText


class ShotRetry(BaseModel):
    ocr: ShotText | None = None


class ShotList(BaseModel):
    category_version: int
    items: list[ShotResponse]
    next_cursor: str | None


class ShotPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_title: UserText | None = None
    user_activity: UserText | None = None
    user_restored: StrictBool = False
    decision: ShotDecision | None = None


def _shot_response(shot: Shot) -> ShotResponse:
    return ShotResponse(
        shot_id=shot.id,
        client_shot_id=shot.client_shot_id,
        saved_at=as_utc(shot.saved_at),
        status=shot.status,
        error_code=shot.error_code,
        created_at=as_utc(shot.created_at),
        updated_at=as_utc(shot.updated_at),
        target=shot.target,
        activity=shot.activity,
        action_type=shot.action_type,
        category_id=shot.category_id,
        category_version=shot.category_version if shot.category_version is not None else CATALOG.category_version,
        p_skip=shot.p_skip,
        model_hidden=shot.model_hidden,
        title_candidates=list(shot.title_candidates or []),
        user_title=shot.user_title,
        user_activity=shot.user_activity,
        user_restored=shot.user_restored,
        decision=shot.decision,
        display_title=shot.user_title or shot.target or shot.activity or None,
        hidden=shot.model_hidden and not shot.user_restored,
        preview_url=f"/shots/{shot.id}/preview" if shot.storage_path else None,
    )


def _owned_shot(shot_id: str, user: CurrentUserDep, session: SessionDep) -> Shot:
    try:
        key = str(uuid.UUID(shot_id))
    except ValueError:
        key = None
    shot = session.scalar(select(Shot).where(Shot.id == key, Shot.user_id == user.id)) if key else None
    if shot is None:
        raise _error(404, "shot_not_found", "캡처를 찾을 수 없어요.")
    return shot


OwnedShotDep = Annotated[Shot, Depends(_owned_shot)]


def _find_upload(session: Session, user_id: str, client_shot_id: str) -> Shot | None:
    return session.scalar(select(Shot).where(Shot.user_id == user_id, Shot.client_shot_id == client_shot_id))


def _remove_upload(storage: PhotoStorage, path: str) -> None:
    try:
        storage.delete_many([path])
    except StorageError:
        logger.warning("DB에 저장하지 못한 캡처 파일을 지우지 못했어요.")


def _check_consent(session: Session, user_id: str, consent: bool) -> None:
    needs_consent, _ = onboarding_state(session, user_id)
    if needs_consent or not consent:
        raise _error(403, "consent_required", "약관과 캡처 분석에 먼저 동의해 주세요.")


def _save_new_shot(session: Session, settings: Settings, shot: Shot) -> tuple[Shot, Job | None]:
    """캡처와 분석 작업을 함께 저장해요. 같은 캡처가 먼저 들어와 있으면 (그 캡처, None)을 돌려줘요."""
    # 같은 사용자 업로드와 계정 삭제는 PostgreSQL에서 프로필 행을 잠가 차례로 처리해요.
    # 잠금은 DB에 기록하는 동안만 걸어요.
    user_id, client_shot_id = shot.user_id, shot.client_shot_id
    profile = session.get(Profile, user_id, with_for_update=True, populate_existing=True)
    if profile is None:
        raise _error(403, "consent_required", "약관과 캡처 분석에 먼저 동의해 주세요.")
    existing = _find_upload(session, user_id, client_shot_id)
    if existing is not None:
        return existing, None

    count = session.scalar(select(func.count()).select_from(Shot).where(Shot.user_id == user_id))
    if count >= settings.shot_upload_limit:
        raise _error(
            422,
            "shot_count_out_of_range",
            f"캡처는 한 사람당 {settings.shot_upload_limit}장까지 올릴 수 있어요.",
        )

    session.add(shot)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        existing = _find_upload(session, user_id, client_shot_id)
        if existing is None:
            raise
        return existing, None
    job = enqueue_shot_analysis(session, shot.id)
    session.commit()
    return shot, job


def _start_analysis(
    background_tasks: BackgroundTasks,
    make_session: sessionmaker[Session],
    job: Job,
    settings: Settings,
    storage: PhotoStorage | None = None,
) -> None:
    if settings.analysis_runner == "inline":
        background_tasks.add_task(run_inline, make_session, job.id, settings, storage)
    else:
        background_tasks.add_task(wake_worker)  # 꺼져 있는 워커 켜기(KAN-47)


@router.post("", response_model=ShotResponse, status_code=201, responses={200: {"model": ShotResponse}})
def upload_shot(
    response: Response,
    background_tasks: BackgroundTasks,
    make_session: SessionMakerDep,
    user: CurrentUserDep,
    session: SessionDep,
    settings: SettingsDep,
    storage: StorageDep,
    client_shot_id: Annotated[str, Form(min_length=1, max_length=CLIENT_PHOTO_ID_MAX_LENGTH)],
    file: Annotated[UploadFile, File(description="캡처 축소본(JPEG, PNG, WebP, HEIC)")],
    captured_at: Annotated[str | None, Form(description="시간대가 있는 ISO 8601 시각")] = None,
    consent: Annotated[bool, Form(description="캡처 분석에 동의하면 true")] = False,
) -> ShotResponse:
    """캡처 한 장을 올려요. 같은 기기 캡처 ID로 다시 보내면 기존 캡처를 돌려줘요."""
    # 이미 올린 캡처면 이미지를 다시 읽지 않고 바로 돌려줘요.
    existing = _find_upload(session, user.id, client_shot_id)
    if existing is not None:
        response.status_code = 200
        return _shot_response(existing)
    _check_consent(session, user.id, consent)

    # 이미지 변환(장당 약 0.5초)과 저장소 업로드는 잠금 밖에서 해요. 잠금 안에서 하면 같은 사람이
    # 동시에 보낸 캡처가 한 장씩 줄을 서서, 168장 올리기에 몇 분이 걸렸어요(KAN-116).
    saved_at = parse_captured_at(captured_at) or utc_now()
    data, content_type, extension = prepare_photo(file, settings, max_edge=settings.shot_max_edge)
    shot_id = str(uuid.uuid4())
    path = f"shots/{user.id}/{shot_id}.{extension}"
    try:
        storage.upload(path, data, content_type)
    except StorageError as exc:
        _remove_upload(storage, path)
        raise _error(503, "storage_unavailable", "캡처를 저장하지 못했어요. 다시 시도해 주세요.") from exc

    new = Shot(
        id=shot_id,
        user_id=user.id,
        client_shot_id=client_shot_id,
        storage_path=path,
        content_type=content_type,
        saved_at=saved_at,
    )
    try:
        shot, job = _save_new_shot(session, settings, new)
    except (HTTPException, IntegrityError):
        # 그사이 탈퇴했거나 한도가 찼으면 올린 파일을 지워요.
        session.rollback()
        _remove_upload(storage, path)
        raise
    if job is None:  # 같은 캡처가 먼저 들어왔어요.
        _remove_upload(storage, path)
        response.status_code = 200
        return _shot_response(shot)
    _start_analysis(background_tasks, make_session, job, settings, storage)
    return _shot_response(shot)


@router.post("/text", response_model=ShotResponse, status_code=201, responses={200: {"model": ShotResponse}})
def upload_shot_text(
    body: ShotTextUpload,
    response: Response,
    background_tasks: BackgroundTasks,
    make_session: SessionMakerDep,
    user: CurrentUserDep,
    session: SessionDep,
    settings: SettingsDep,
) -> ShotResponse:
    """아이폰이 캡처에서 읽은 글자만 올려요(KAN-128). 이미지는 받지 않고, 글자는 분석이 끝나면 지워요."""
    existing = _find_upload(session, user.id, body.client_shot_id)
    if existing is not None:
        response.status_code = 200
        return _shot_response(existing)
    _check_consent(session, user.id, body.consent)
    new = Shot(
        id=str(uuid.uuid4()),
        user_id=user.id,
        client_shot_id=body.client_shot_id,
        saved_at=parse_captured_at(body.captured_at) or utc_now(),
        ocr=body.ocr.model_dump(),
    )
    shot, job = _save_new_shot(session, settings, new)
    if job is None:
        response.status_code = 200
    else:
        _start_analysis(background_tasks, make_session, job, settings)
    return _shot_response(shot)


def _encode_cursor(shot: Shot) -> str:
    value = f"{as_utc(shot.saved_at).isoformat()}/{shot.id}"
    return base64.urlsafe_b64encode(value.encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        raw = base64.b64decode(cursor, altchars=b"-_", validate=True).decode()
        saved_at, shot_id = raw.split("/", 1)
        timestamp = datetime.fromisoformat(saved_at)
        if timestamp.tzinfo is None:
            raise ValueError
        return as_utc(timestamp), str(uuid.UUID(shot_id))
    except (ValueError, OverflowError) as exc:
        raise _error(422, "invalid_cursor", "목록을 처음부터 다시 불러와 주세요.") from exc


def shots_waiting_too_long(session: Session, settings: Settings, user_id: str) -> bool:
    """워커가 막 끝나는 순간에 캡처가 올라오면 켜기를 놓칠 수 있어요(KAN-47). 목록을 볼 때 한 번 더 켜요.

    잇기는 방을 볼 때(app/rooms.py waiting_too_long) 다시 켜고, 캡처는 목록을 볼 때 다시 켜요.
    """
    if settings.analysis_runner != "worker":
        return False
    cutoff = utc_now() - timedelta(seconds=WAKE_AGAIN_AFTER_SECONDS)
    waiting = session.scalar(
        select(Job.id)
        .join(Shot, Shot.id == Job.shot_id)
        .where(Job.kind == SHOT_JOB_KIND, Job.status == "queued", Job.created_at <= cutoff, Shot.user_id == user_id)
        .limit(1)
    )
    return waiting is not None


@router.get("", response_model=ShotList)
def list_shots(
    background_tasks: BackgroundTasks,
    user: CurrentUserDep,
    session: SessionDep,
    settings: SettingsDep,
    category: Annotated[str | None, Query(max_length=40)] = None,
    decision: Literal["next_year", "done", "past", "none"] | None = None,
    cursor: Annotated[str | None, Query(max_length=128)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    include_hidden: bool = False,
    hidden_only: bool = False,
) -> ShotList:
    """내 캡처를 저장 시각 최신순으로 돌려줘요."""
    expire_stale_shot_jobs(session, settings, user_id=user.id)
    if shots_waiting_too_long(session, settings, user.id):
        background_tasks.add_task(wake_worker)
    query = select(Shot).where(Shot.user_id == user.id)
    if category is not None:
        query = query.where(Shot.category_id == category)
    if decision is not None:
        query = query.where(Shot.decision == (None if decision == "none" else decision))
    if hidden_only:
        query = query.where(and_(Shot.model_hidden.is_(True), Shot.user_restored.is_(False)))
    elif not include_hidden:
        query = query.where(or_(Shot.model_hidden.is_(False), Shot.user_restored.is_(True)))
    if cursor is not None:
        query = query.where(tuple_(Shot.saved_at, Shot.id) < _decode_cursor(cursor))
    rows = list(session.scalars(query.order_by(Shot.saved_at.desc(), Shot.id.desc()).limit(limit + 1)))
    return ShotList(
        category_version=CATALOG.category_version,
        items=[_shot_response(shot) for shot in rows[:limit]],
        next_cursor=_encode_cursor(rows[limit - 1]) if len(rows) > limit else None,
    )


@router.get("/{shot_id}", response_model=ShotResponse)
def get_shot(
    shot: OwnedShotDep, session: SessionDep, settings: SettingsDep, background_tasks: BackgroundTasks
) -> ShotResponse:
    expire_stale_shot_jobs(session, settings, shot_id=shot.id)
    if shot.status == "queued" and shots_waiting_too_long(session, settings, shot.user_id):
        background_tasks.add_task(wake_worker)
    return _shot_response(shot)


@router.get("/{shot_id}/preview", response_class=Response)
def preview_shot(
    shot: OwnedShotDep,
    storage: StorageDep,
    width: Annotated[int | None, Query(ge=64, le=1024, description="목록 썸네일용. 긴 변을 이 크기로 줄여요")] = None,
) -> Response:
    if shot.storage_path is None:
        raise _error(404, "shot_image_not_found", "이 캡처는 이미지를 서버에 올리지 않았어요.")
    try:
        data = storage.download(shot.storage_path)
    except StorageError as exc:
        raise _error(503, "storage_unavailable", "캡처 이미지를 불러오지 못했어요.") from exc
    if width is not None:
        # 전체 캡처 목록(KAN-106)은 수백 장을 한 번에 보여 줘서 원본(긴 변 최대 3000px) 대신 줄인 그림을 보내요.
        data = shrink_image(data, shot.content_type, width)
    return Response(data, media_type=shot.content_type, headers={"Cache-Control": "private, no-store"})


@router.patch("/{shot_id}", response_model=ShotResponse)
def patch_shot(shot: OwnedShotDep, body: ShotPatch, session: SessionDep) -> ShotResponse:
    changes = body.model_dump(exclude_unset=True)
    for field in ("user_title", "user_activity"):
        if field in changes:
            changes[field] = changes[field] or None
    if changes:
        shot = session.scalars(
            update(Shot)
            .where(Shot.id == shot.id)
            .values(**changes)
            .returning(Shot)
            .execution_options(populate_existing=True)
        ).one_or_none()
        if shot is None:
            raise _error(404, "shot_not_found", "캡처를 찾을 수 없어요.")
        session.commit()
    return _shot_response(shot)


@router.delete("/{shot_id}", status_code=204, response_class=Response)
def delete_shot(shot: OwnedShotDep, session: SessionDep, storage: StorageDep) -> Response:
    """캡처와 분석 결과를 지워요(KAN-144). 이 캡처로 만든 버킷 항목은 남아요."""
    if shot.storage_path is not None:
        # 파일을 먼저 지워요. 실패하면 캡처를 남겨서 다시 지울 수 있게 해요.
        try:
            storage.delete_many([shot.storage_path])
        except StorageError as exc:
            raise _error(503, "storage_unavailable", "캡처를 지우지 못했어요. 다시 시도해 주세요.") from exc
    # 분석 중이던 워커는 캡처가 없으면 결과를 버려요. 테스트 SQLite는 외래 키를 확인하지 않아 직접 지워요.
    session.execute(delete(Job).where(Job.shot_id == shot.id))
    session.execute(delete(BucketItemShot).where(BucketItemShot.shot_id == shot.id))
    session.execute(delete(Shot).where(Shot.id == shot.id))
    session.commit()
    return Response(status_code=204)


@router.post("/{shot_id}/analysis/retry", response_model=ShotResponse)
def retry_shot(
    shot: OwnedShotDep,
    session: SessionDep,
    settings: SettingsDep,
    make_session: SessionMakerDep,
    background_tasks: BackgroundTasks,
    body: ShotRetry | None = None,
) -> ShotResponse:
    expire_stale_shot_jobs(session, settings, shot_id=shot.id)
    # 계정 삭제와 같은 순서로 잠가서 삭제가 진행 중인 캡처에는 작업을 추가하지 않아요.
    profile = session.get(Profile, shot.user_id, with_for_update=True)
    if profile is None:
        raise _error(404, "shot_not_found", "캡처를 찾을 수 없어요.")
    values: dict = {"status": "queued", "error_code": None}
    if shot.storage_path is None:
        # 글자 원문은 실패해도 지워서, 다시 분석하려면 앱이 사진첩에서 다시 읽어 보내요(KAN-128).
        ocr = body.ocr if body is not None else None
        if shot.status == "failed" and ocr is None:
            raise _error(422, "shot_text_required", "캡처의 글자를 다시 읽어 보내 주세요.")
        values["ocr"] = ocr.model_dump() if ocr is not None else None
    queued = session.scalars(
        update(Shot)
        .where(Shot.id == shot.id, Shot.status == "failed")
        .values(**values)
        .returning(Shot)
        .execution_options(populate_existing=True)
    ).one_or_none()
    if queued is None:
        raise _error(409, "invalid_shot_state", "분석에 실패한 캡처만 다시 분석할 수 있어요.")
    job = enqueue_shot_analysis(session, queued.id)
    session.commit()
    _start_analysis(background_tasks, make_session, job, settings)
    return _shot_response(queued)
