"""분석 작업 실행. 지금은 가짜 분석이에요.

두 사람이 모두 제출하면 app/photos.py가 jobs에 작업 한 줄(queued)을 만들어요.
설정 ANALYSIS_RUNNER=worker면 따로 띄운 분석 워커(app/worker.py)가 줄에서 가져가 돌려요(KAN-43).
모델(MegaLoc, 메모리 약 2GB)을 API 서버에 올리면 다른 요청까지 느려지고, 방이 몰리면 워커만 늘리면 되게 하려는 거예요.
ANALYSIS_RUNNER=inline(워커 배포 전 기본값)이면 예전처럼 API 서버가 응답 뒤 같은 프로세스에서 돌려요.

    queued ──(워커가 가져감, claim_next_job)──> processing → succeeded → 후보 저장, 방 reviewing 또는 no_candidates
                                                          → failed    → 방 analysis_failed

워커를 여러 대 띄워도 작업 하나는 한 워커만 가져가요. 줄에서 고를 때 다른 워커가 잡고 있는 줄은 건너뛰고
(PostgreSQL SELECT ... FOR UPDATE SKIP LOCKED), 상태를 queued → processing으로 바꾸는 UPDATE가 성공한 워커만 돌려요.

멈춘 작업은 실패로 바꿔요. 대기 시간과 분석 시간을 따로 재서, 줄이 길어도 기다리는 동안은 실패하지 않아요.
따로 도는 감시 프로그램 없이, 방이나 작업을 조회할 때와 다시 시도, 다시 고르기를 누를 때 확인해요(expire_stale_analysis).

    processing 이 ANALYSIS_TIMEOUT_SECONDS(기본 10분) 넘음       → failed(analysis_timeout, retryable)
    queued     가 ANALYSIS_QUEUE_TIMEOUT_SECONDS(기본 1시간) 넘음 → failed(analysis_timeout, retryable)
                                                                  → 방 analysis_failed → 「다시 시도」, 「다시 고르기」

분석 대상 기간: 설정 TARGET_YEAR(기본 2026)의 1월 1일~12월 31일(한국 시각)에 찍은 사진만 써요.
기간 밖 사진과 촬영 시각을 모르는 사진은 분석에서 빼요(in_target_year).

가짜 분석 규칙: 제출한 사진을 촬영 시각 순으로 늘어놓고, 앞 사진과 30분 안쪽이면 같은 묶음으로 이어요.
서로 다른 두 사람 이상의 사진이 든 묶음이 후보예요. 두 사람 사진의 시각 차이가 작을수록 좋은 후보예요.

후보 고르기(pick_by_month): 최대 24개(MAX_CANDIDATES). 한 달에 몰리지 않고 한 해가 고루 나오게 골라요.

    1차  달마다 가장 좋은 후보 1개씩
    2차  달마다 두 번째로 좋은 후보 1개씩 (CANDIDATES_PER_MONTH = 2)
    3차  남는 자리는 달과 상관없이 좋은 순서로
    (한 차례 안에서 자리가 모자라면 좋은 후보부터 들어가요)

    예) 3월 후보 5개, 7월 1개, 12월 2개 → 1차 3월①, 7월①, 12월① → 2차 3월②, 12월② → 3차 3월③④⑤

가짜 분석은 사진 내용을 보지 않아요. 설정 LINKING_ENGINE=model이면 분석 워커가 find_fake_candidates 대신
잇기 모델 v1(app/linking.py find_model_candidates, KAN-44)로 후보를 찾아요. 기간 거르기, 후보 고르기(pick_by_month),
저장(save_candidates)과 방 상태 바꾸기는 둘이 같이 써요.
"""

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from itertools import combinations

from sqlalchemy import and_, case, exists, func, or_, select, update
from sqlalchemy.orm import Session, aliased

from app.config import get_settings
from app.models import (
    CANDIDATES_PER_MONTH,
    MAX_CANDIDATES,
    SHOT_JOB_KIND,
    Candidate,
    CandidatePhoto,
    CandidateResponse,
    Job,
    Photo,
    Room,
    RoomMember,
    Shot,
    SubmissionPhoto,
    utc_now,
)
from app.push import analysis_finished, notify_after_commit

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
    storage_path: str | None = None  # 모델 분석이 Storage에서 사진을 받을 때 써요(KAN-44).
    person_mask_path: str | None = None  # 사람 마스크(KAN-45). 없으면 마스크 없이 분석해요.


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


def in_target_year(photo: SubmittedPhoto, target_year: int) -> bool:
    """한국 시각으로 target_year 1월 1일~12월 31일에 찍은 사진이면 True. 촬영 시각을 모르면 False."""
    return photo.captured_at is not None and photo.captured_at.astimezone(EVENT_TIMEZONE).year == target_year


def pick_by_month(
    ranked: list[CandidateDraft], limit: int = MAX_CANDIDATES, per_month: int = CANDIDATES_PER_MONTH
) -> list[CandidateDraft]:
    """좋은 순서로 늘어선 후보(ranked)에서 달마다 per_month개를 먼저 챙기고, 남는 자리는 좋은 순서로 채워요."""
    seen_in_month: dict[tuple[int, int], int] = {}
    keyed = []
    for rank, draft in enumerate(ranked):
        month = (draft.event_date.year, draft.event_date.month)
        turn = seen_in_month.get(month, 0)  # 이 달에서 몇 번째로 좋은 후보인지(0부터)
        seen_in_month[month] = turn + 1
        keyed.append(((min(turn, per_month), rank), draft))
    keyed.sort(key=lambda item: item[0])
    return [draft for _, draft in keyed[:limit]]


def find_fake_candidates(photos: list[SubmittedPhoto]) -> list[CandidateDraft]:
    """촬영 시각만 보고 후보를 찾아요. 시각을 모르는 사진은 쓰지 않아요. 고르기는 pick_by_month가 해요."""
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
    drafts.sort(key=lambda item: item[0])  # 시각 차이가 작은(좋은) 후보부터
    return pick_by_month([draft for _, draft in drafts])


def candidate_finder() -> Callable[[list[SubmittedPhoto]], list[CandidateDraft]]:
    """설정 LINKING_ENGINE에 맞는 후보 찾기. fake면 find_fake_candidates, model이면 잇기 모델 v1(KAN-44)."""
    if get_settings().linking_engine == "model":
        from app.linking import model_finder  # torch는 모델을 쓰는 워커에서만 불러와요.

        return model_finder()
    return find_fake_candidates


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
        # 커밋되면 방의 모든 사람에게 "분석이 끝났어요" 푸시(KAN-48). 워커에서 돌아도 똑같아요.
        members = session.scalars(select(RoomMember.user_id).where(RoomMember.room_id == room.id))
        notify_after_commit(session, members, analysis_finished(room.id, room_status))


def expire_stale_analysis(
    session: Session, room: Room, timeout_seconds: int, queue_timeout_seconds: int, *, notify: bool = True
) -> bool:
    """방의 분석 작업이 멈췄으면 실패로 바꿔요. 바꿨으면 True(커밋은 부른 쪽에서).

    방 줄을 잠근(with_for_update) 상태에서 불러요.
    분석 중(processing)이면 시작부터 timeout_seconds, 대기 중(queued)이면 만든 때부터 queue_timeout_seconds로 재요.

    notify=True면 워커가 실패로 끝낼 때(_finish_room)와 똑같이 방의 모든 사람에게 "분석 끝남(실패)" 푸시를 보내요.
    커밋된 뒤에만 가요. 「다시 시도」와 「다시 고르기」는 같은 요청에서 방을 곧바로 다음 상태로 바꾸니
    "다시 시도해 주세요" 알림이 엇갈리지 않게 notify=False로 불러요.
    """
    if room.status != "analyzing" or room.job_id is None:
        return False
    job = session.get(Job, room.job_id, with_for_update=True, populate_existing=True)
    if job is not None and job.status == "succeeded":
        return False
    if job is not None and job.status != "failed":  # 실패한 작업인데 방만 analyzing으로 남은 경우는 바로 맞춰요.
        now = utc_now()
        if not job_expired(job, now, timeout_seconds, queue_timeout_seconds):
            return False
        fail_job(job, "analysis_timeout", now)
        logger.warning("분석 작업 %s가 시간 제한을 넘겨 실패로 바꿨어요", job.id)
    room.status = "analysis_failed"
    if notify:
        members = session.scalars(select(RoomMember.user_id).where(RoomMember.room_id == room.id))
        notify_after_commit(session, members, analysis_finished(room.id, room.status))
    return True


def job_expired(job: Job, now: datetime, timeout_seconds: int, queue_timeout_seconds: int) -> bool:
    if job.status == "processing" and job.started_at is not None:
        return now - as_utc(job.started_at) >= timedelta(seconds=timeout_seconds)
    return now - as_utc(job.created_at) >= timedelta(seconds=queue_timeout_seconds)


def fail_job(job: Job, error_code: str, now: datetime) -> None:
    job.status = "failed"
    job.error_code = error_code
    job.error_retryable = True
    job.finished_at = now


def _still_mine(session: Session, job: Job) -> bool:
    """결과를 저장하기 직전에 작업을 잠그고 다시 읽어요. 그사이 시간 초과로 실패 처리됐으면 False."""
    session.refresh(job, with_for_update=True)
    return job.status == "processing"


def claim_job(session: Session, job_id: str) -> bool:
    """작업을 queued → processing으로 바꾸고 커밋해요. 이 UPDATE가 성공한 쪽만 작업을 돌려요.

    다른 워커나 API 서버가 먼저 가져갔거나 이미 끝난 작업이면 False.
    """
    claimed = session.execute(
        update(Job)
        .where(Job.id == job_id, Job.status == "queued")
        .values(status="processing", started_at=utc_now())
        .returning(Job.shot_id)
        .execution_options(synchronize_session=False)
    ).one_or_none()
    if claimed is not None and claimed.shot_id is not None:
        session.execute(update(Shot).where(Shot.id == claimed.shot_id).values(status="analyzing"))
    session.commit()
    return claimed is not None


def _queued_jobs(kinds: tuple[str, ...]):
    queued = select(Job.id).where(Job.status == "queued", Job.kind.in_(kinds))
    if SHOT_JOB_KIND not in kinds:
        return queued.order_by(Job.created_at, Job.id)

    # 사용자마다 최신 캡처 하나를 먼저 내보내요. 다른 워커가 그 작업을 잡고 있으면 다른 사용자가 기회를 얻어요.
    # 한 번 실패했던 캡처는 그 사용자의 새 캡처 뒤로 보내요. 워커를 멈추게 하는 캡처가 있어도 나머지를 막지 않아요(KAN-141).
    earlier = aliased(Job)
    failed_before = exists().where(earlier.shot_id == Shot.id, earlier.status == "failed").correlate(Shot)
    heads = (
        select(
            Job.id.label("job_id"),
            Shot.user_id,
            func.row_number().over(
                partition_by=Shot.user_id,
                order_by=(case((failed_before, 1), else_=0), Shot.saved_at.desc(), Shot.id.desc()),
            ).label("position"),
            func.min(Job.created_at).over(partition_by=Shot.user_id).label("first_waiting_at"),
        )
        .join(Shot, Shot.id == Job.shot_id)
        .where(Job.kind == SHOT_JOB_KIND, Job.status == "queued")
        .subquery()
    )
    last_started_at = (
        select(func.max(Job.started_at))
        .join(Shot, Shot.id == Job.shot_id)
        .where(Shot.user_id == heads.c.user_id)
        .correlate(heads)
        .scalar_subquery()
    )
    turn = case(
        (Job.kind == SHOT_JOB_KIND, func.coalesce(last_started_at, heads.c.first_waiting_at)),
        else_=Job.created_at,
    )
    # 잇기는 친구가 결과를 기다리고 대기 1시간을 넘기면 실패해서, 캡처가 아무리 쌓여도 먼저 가져가요(홍보 대비, 12/22).
    linking_first = case((Job.kind == SHOT_JOB_KIND, 1), else_=0)
    return (
        queued.outerjoin(heads, and_(heads.c.job_id == Job.id, heads.c.position == 1))
        .where(or_(Job.kind != SHOT_JOB_KIND, heads.c.job_id.is_not(None)))
        .order_by(linking_first, turn, Job.created_at, Job.id)
    )


def claim_next_job(session: Session, kinds: tuple[str, ...] = ("linking",)) -> str | None:
    """다른 워커가 잠근 줄은 건너뛰고, 조건부 UPDATE에 성공한 작업만 가져와요."""
    # PostgreSQL에서는 한 작업만 잠가 다른 워커가 나머지 작업을 바로 가져갈 수 있게 해요.
    # SQLite에서는 행 잠금이 없으므로 먼저 읽은 작업을 놓쳐도 다음 후보를 시도해요.
    limit = 1 if session.get_bind().dialect.name == "postgresql" else 5
    waiting = session.scalars(_queued_jobs(kinds).limit(limit).with_for_update(of=Job, skip_locked=True)).all()
    for job_id in waiting:
        if claim_job(session, job_id):
            return job_id
    session.rollback()  # 잡아 둔 줄의 잠금을 풀어요.
    return None


def run_analysis(make_session: Callable[[], Session], job_id: str, target_year: int | None = None) -> None:
    """이미 가져온(processing) 작업을 돌려요. 워커와 inline 모드가 같이 써요.

    target_year를 안 주면 설정값(TARGET_YEAR)을 써요.
    """
    if target_year is None:
        target_year = get_settings().target_year
    with make_session() as session:
        job = session.get(Job, job_id)
        if job is None or job.status != "processing":  # 그사이 시간 초과로 실패 처리된 작업
            return

        try:
            rows = session.execute(
                select(
                    SubmissionPhoto.photo_id,
                    SubmissionPhoto.user_id,
                    Photo.captured_at,
                    Photo.storage_path,
                    Photo.person_mask_path,
                )
                .join(Photo, Photo.id == SubmissionPhoto.photo_id)
                .where(SubmissionPhoto.room_id == job.room_id)
            ).all()
            photos = [
                SubmittedPhoto(
                    photo_id, user_id, as_utc(captured_at) if captured_at is not None else None, path, mask_path
                )
                for photo_id, user_id, captured_at, path, mask_path in rows
            ]
            # 모델 분석은 사진을 받고 계산하는 동안 DB 연결을 쥐고 있지 않게 여기서 트랜잭션을 끝내요.
            session.commit()

            # 대상 기간(TARGET_YEAR) 밖에서 찍은 사진은 분석에서 빼요.
            drafts = candidate_finder()([p for p in photos if in_target_year(p, target_year)])
            if not _still_mine(session, job):
                # 너무 오래 걸려 이미 실패로 바뀐 작업이에요. 늦게 나온 결과는 버려요(사용자는 다시 시도로 새 작업을 만들어요).
                session.rollback()
                return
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
            job = session.get(Job, job_id, with_for_update=True)
            if job is None or job.status != "processing":  # 이미 시간 초과로 실패 처리된 작업
                return
            fail_job(job, "analysis_error", utc_now())
            _finish_room(session, job, "analysis_failed")
            session.commit()


def run_fake_analysis(make_session: Callable[[], Session], job_id: str, target_year: int | None = None) -> None:
    """inline 모드: 작업 하나를 가져와 바로 돌려요(API 서버가 응답 뒤에 불러요). 이미 누가 가져갔으면 아무것도 안 해요."""
    with make_session() as session:
        if not claim_job(session, job_id):
            return
    run_analysis(make_session, job_id, target_year)
