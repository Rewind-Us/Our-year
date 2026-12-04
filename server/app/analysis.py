"""분석 작업 실행. 지금은 가짜 분석이에요.

두 사람이 모두 제출하면 app/photos.py가 jobs에 작업 한 줄(queued)을 만들고, 응답을 보낸 뒤
run_fake_analysis를 불러요. 흐름은 진짜 분석과 같아요.

    queued → processing → succeeded  → 후보 저장, 방 reviewing(후보 있음) 또는 no_candidates(후보 없음)
                        → failed     → 방 analysis_failed

가짜 분석 규칙: 제출한 사진을 촬영 시각 순으로 늘어놓고, 앞 사진과 30분 안쪽이면 같은 묶음으로 이어요.
서로 다른 두 사람 이상의 사진이 든 묶음이 후보예요. 두 사람 사진의 시각 차이가 가장 작은 묶음부터 최대 3개(MAX_CANDIDATES)를 골라요.
사진 내용은 보지 않아요. MegaLoc 모델(ml/linking/v1)을 붙이는 작업(묶음 D)에서 find_fake_candidates만
진짜 분석으로 바꾸면 돼요. 후보를 저장하는 save_candidates와 방 상태 바꾸기는 그대로 써요.
"""

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from itertools import combinations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    MAX_CANDIDATES,
    Candidate,
    CandidatePhoto,
    CandidateResponse,
    Job,
    Photo,
    Room,
    RoomMember,
    SubmissionPhoto,
    utc_now,
)

logger = logging.getLogger(__name__)

FAKE_MATCH_WINDOW = timedelta(minutes=30)
# 후보의 날짜(event_date)는 한국 시각으로 정해요. 한국은 서머타임이 없어 +9시간 고정이에요.
# (zoneinfo는 Windows에서 tzdata 패키지가 따로 필요해서 쓰지 않아요.)
EVENT_TIMEZONE = timezone(timedelta(hours=9))


@dataclass
class SubmittedPhoto:
    photo_id: str
    user_id: str
    captured_at: datetime | None


@dataclass
class CandidateDraft:
    """분석이 찾은 후보 하나. 진짜 분석(MegaLoc)도 이 모양으로 돌려주면 돼요."""

    photo_ids: list[str]
    event_date: date
    time_gap_minutes: int | None = None
    match_kind: str | None = None  # same_scene, photo_of_each_other, together_in_photo. 모르면 None


def as_utc(value: datetime) -> datetime:
    """DB에서 읽은 시각을 UTC로 맞춰요. SQLite(테스트)는 시간대를 빼고 돌려줘서, 그때는 UTC로 저장한 값이에요."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def find_fake_candidates(photos: list[SubmittedPhoto]) -> list[CandidateDraft]:
    """촬영 시각만 보고 후보를 찾아요. 시각을 모르는 사진은 쓰지 않아요."""
    timed = sorted((p for p in photos if p.captured_at is not None), key=lambda p: p.captured_at)
    groups: list[list[SubmittedPhoto]] = []
    for photo in timed:
        if groups and photo.captured_at - groups[-1][-1].captured_at <= FAKE_MATCH_WINDOW:
            groups[-1].append(photo)
        else:
            groups.append([photo])

    drafts: list[tuple[timedelta, CandidateDraft]] = []
    for group in groups:
        by_user: dict[str, list[datetime]] = {}
        for photo in group:
            by_user.setdefault(photo.user_id, []).append(photo.captured_at)
        if len(by_user) < 2:
            continue  # 한 사람 사진끼리는 후보가 아니에요.
        gap = min(abs(a - b) for first, second in combinations(by_user.values(), 2) for a in first for b in second)
        if gap > FAKE_MATCH_WINDOW:
            continue
        drafts.append(
            (
                gap,
                CandidateDraft(
                    photo_ids=[p.photo_id for p in group],
                    event_date=group[0].captured_at.astimezone(EVENT_TIMEZONE).date(),
                    time_gap_minutes=int(gap.total_seconds() // 60),
                ),
            )
        )
    drafts.sort(key=lambda item: item[0])
    return [draft for _, draft in drafts[:MAX_CANDIDATES]]


def save_candidates(session: Session, job: Job, drafts: list[CandidateDraft]) -> None:
    """후보와 참여자별 답(처음엔 공개 pending, 확인 pending)을 저장해요."""
    member_ids = list(session.scalars(select(RoomMember.user_id).where(RoomMember.room_id == job.room_id)))
    for draft in drafts[:MAX_CANDIDATES]:
        candidate = Candidate(
            id=str(uuid.uuid4()),
            room_id=job.room_id,
            round=job.round,
            job_id=job.id,
            event_date=draft.event_date,
            match_kind=draft.match_kind,
            time_gap_minutes=draft.time_gap_minutes,
        )
        session.add(candidate)
        session.flush()
        session.add_all(CandidatePhoto(candidate_id=candidate.id, photo_id=pid) for pid in dict.fromkeys(draft.photo_ids))
        session.add_all(
            CandidateResponse(candidate_id=candidate.id, user_id=user_id, room_id=job.room_id) for user_id in member_ids
        )
    session.flush()


def _finish_room(session: Session, job: Job, room_status: str) -> None:
    room = session.get(Room, job.room_id, with_for_update=True)
    # 그사이 다시 고르기 등으로 방이 다른 작업을 보고 있으면 방 상태는 건드리지 않아요.
    if room is not None and room.job_id == job.id and room.status == "analyzing":
        room.status = room_status


def run_fake_analysis(make_session: Callable[[], Session], job_id: str) -> None:
    with make_session() as session:
        job = session.get(Job, job_id, with_for_update=True)
        if job is None or job.status != "queued":  # 이미 누가 시작했거나 끝난 작업
            return
        job.status = "processing"
        job.started_at = utc_now()
        session.commit()

        try:
            rows = session.execute(
                select(SubmissionPhoto.photo_id, SubmissionPhoto.user_id, Photo.captured_at)
                .join(Photo, Photo.id == SubmissionPhoto.photo_id)
                .where(SubmissionPhoto.room_id == job.room_id)
            ).all()
            photos = [
                SubmittedPhoto(photo_id, user_id, as_utc(captured_at) if captured_at is not None else None)
                for photo_id, user_id, captured_at in rows
            ]

            drafts = find_fake_candidates(photos)
            save_candidates(session, job, drafts)
            found = bool(drafts)
            job.progress_total = len(rows)
            job.progress_done = len(rows)
            job.status = "succeeded"
            job.finished_at = utc_now()
            _finish_room(session, job, "reviewing" if found else "no_candidates")
            session.commit()
        except Exception:
            logger.exception("분석 작업 %s 실패", job_id)
            session.rollback()
            job = session.get(Job, job_id)
            if job is None:
                return
            job.status = "failed"
            job.error_code = "analysis_error"
            job.error_retryable = True
            job.finished_at = utc_now()
            _finish_room(session, job, "analysis_failed")
            session.commit()
