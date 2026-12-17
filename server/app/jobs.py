"""분석 작업 조회 API: GET /jobs/{job_id}.

방이 analyzing이면 앱은 방 응답의 job_id로 이 API를 불러 진행 상황을 봐요.
작업이 끝나면 방 상태도 바뀌니(reviewing, no_candidates, analysis_failed) 방을 다시 조회해요.
작업이 속한 방의 참여자만 볼 수 있어요.
"""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import CurrentUser, get_current_user
from app.config import Settings, get_settings
from app.db import get_session
from app.models import SHOT_JOB_KIND, Job, Room
from app.rooms import _error, _is_member, _not_room_member, expire_if_stale

router = APIRouter(tags=["jobs"])

CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


class JobProgress(BaseModel):
    done: int
    total: int


class JobError(BaseModel):
    code: str
    retryable: bool


class JobResponse(BaseModel):
    job_id: str
    kind: Literal["linking", "shots"]
    status: Literal["queued", "processing", "succeeded", "failed"]
    progress: JobProgress | None
    error: JobError | None


def build_job(job: Job) -> JobResponse:
    progress = None
    if job.progress_total is not None:
        progress = JobProgress(done=job.progress_done or 0, total=job.progress_total)
    error = None
    if job.status == "failed":
        error = JobError(code=job.error_code or "analysis_error", retryable=bool(job.error_retryable))
    return JobResponse(job_id=job.id, kind=job.kind, status=job.status, progress=progress, error=error)


@router.get("/jobs/{job_id}", response_model=JobResponse)
def read_job(job_id: uuid.UUID, user: CurrentUserDep, session: SessionDep, settings: SettingsDep) -> JobResponse:
    """분석 작업의 진행 상황. queued, processing, succeeded, failed. 너무 오래 멈춘 작업은 여기서 failed로 바꿔요."""
    job = session.get(Job, str(job_id))
    if job is None or job.kind == SHOT_JOB_KIND:
        raise _error(status.HTTP_404_NOT_FOUND, "job_not_found", "분석 작업을 찾을 수 없어요.")
    if not _is_member(session, job.room_id, user.id):
        raise _not_room_member()
    if job.status in ("queued", "processing"):
        room = session.get(Room, job.room_id)
        if room is not None and room.job_id == job.id:
            expire_if_stale(session, room, settings)
            session.refresh(job)
    return build_job(job)
