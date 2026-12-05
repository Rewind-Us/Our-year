"""분석 작업 실행. 지금은 가짜 분석이에요.

두 사람이 모두 제출하면 app/photos.py가 jobs에 작업 한 줄(queued)을 만들고, 응답을 보낸 뒤
run_fake_analysis를 불러요. 흐름은 진짜 분석과 같아요.

    queued → processing → succeeded  → 방 reviewing(후보 있음) 또는 no_candidates(후보 없음)
                        → failed     → 방 analysis_failed

가짜 분석 규칙: 서로 다른 두 사람의 사진 중 촬영 시각이 30분 안쪽인 쌍이 하나라도 있으면 "후보 있음"이에요.
사진 내용은 보지 않아요. 앱과 서버의 상태 흐름을 먼저 맞추려는 자리표시이고,
MegaLoc 모델(ml/linking/v1)을 붙이는 작업(묶음 D)에서 이 함수를 진짜 분석으로 바꿔요.
후보 목록 저장(candidates)은 공개 승인 작업(묶음 B)에서 만들어요.
"""

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from itertools import combinations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Job, Photo, Room, SubmissionPhoto, utc_now

logger = logging.getLogger(__name__)

FAKE_MATCH_WINDOW = timedelta(minutes=30)


def as_utc(value: datetime) -> datetime:
    """DB에서 읽은 시각을 UTC로 맞춰요. SQLite(테스트)는 시간대를 빼고 돌려줘서, 그때는 UTC로 저장한 값이에요."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def has_fake_candidate(times_by_user: dict[str, list[datetime]]) -> bool:
    for first, second in combinations(times_by_user.values(), 2):
        for a in first:
            for b in second:
                if abs(a - b) <= FAKE_MATCH_WINDOW:
                    return True
    return False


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
                select(SubmissionPhoto.user_id, Photo.captured_at)
                .join(Photo, Photo.id == SubmissionPhoto.photo_id)
                .where(SubmissionPhoto.room_id == job.room_id)
            ).all()
            times_by_user: dict[str, list[datetime]] = {}
            for user_id, captured_at in rows:
                times = times_by_user.setdefault(user_id, [])
                if captured_at is not None:
                    times.append(as_utc(captured_at))

            found = has_fake_candidate(times_by_user)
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
