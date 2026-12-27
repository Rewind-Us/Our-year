"""DB 테이블 모양.

실제 Supabase에는 migrations/ 폴더의 SQL 파일(0001, 0002, ...)로 같은 테이블을 만들어요.
이 파일을 바꾸면 SQL 파일도 같이 바꿔야 해요.

- profiles: 사용자 한 명당 한 줄. 닉네임을 저장해요.
- consents: 동의할 때마다 한 줄씩 쌓여요(지우거나 고치지 않음).
  같은 종류는 가장 나중에 쌓인 줄(id가 가장 큰 줄)이 지금 상태예요. "언제 무엇에 동의했는지" 기록이 남아요.
- rooms: 방 하나당 한 줄. 초대 코드와 방 상태를 저장해요.
- rooms: 정원(capacity)도 방마다 저장해요. 기본은 설정값 ROOM_CAPACITY(첫 베타는 2명)예요.
- room_members: 방에 들어간 사람 한 명당 한 줄. 자리 번호(seat)는 1(만든 사람), 2, 3...(들어온 순서)이에요.
  (방, 자리 번호)가 겹치지 않게 막아서, 두 사람이 동시에 같은 자리에 앉으려 해도 한 명만 들어가요.
- photos: 방에 올린 사진(축소본) 한 장당 한 줄. 파일은 Supabase Storage에 있고 여기엔 위치만 적어요.
  (방, 사용자, client_photo_id)가 겹치지 않아서 같은 사진을 다시 올려도 한 줄만 생겨요.
- submissions: 한 사람이 사진을 제출하면 한 줄. 이 줄이 있으면 members[].submission_status가 submitted예요.
- submission_photos: 제출에 들어간 사진 한 장당 한 줄.
- analysis_consents: 사진 분석 동의 한 번당 한 줄(제출할 때). 지우거나 고치지 않고 쌓아요.
- jobs: 분석 작업 하나당 한 줄. 두 사람이 모두 제출하면 방마다 회차(round)당 하나 생겨요.
- candidates: 분석이 찾은 "같이 보낸 순간" 후보 하나당 한 줄. 회차마다 최대 24개(MAX_CANDIDATES)예요.
- candidate_photos: 후보에 들어간 사진 한 장당 한 줄. 두 사람의 사진이 섞여 있어요.
- candidate_responses: 후보마다 참여자 한 명당 한 줄. 공개 여부(visibility)와 같은 순간 답(confirmation)을 적어요.
  후보 상태(candidate_status)는 따로 저장하지 않고 이 두 칸에서 계산해요(app/candidates.py).
- push_tokens: 휴대폰 한 대의 푸시 토큰(Expo push token)당 한 줄(KAN-48). 한 사람이 휴대폰 여러 대를 쓰면 여러 줄이에요.
- room_closures: 친구가 나가거나 계정을 지워 방이 닫혔을 때, 남은 사람 한 명당 한 줄(KAN-48).
  방과 사진은 모두 지우고 "이 방은 친구가 떠나서 닫혔다"는 사실만 남겨요. 떠난 사람이 누군지는 적지 않아요.

- shots: 내가 올린 캡처 한 장과 분석 상태, 모델 결과, 사용자 수정을 저장해요.
- bucket_items, bucket_item_shots, bucket_proposals, bucket_proposal_items, shared_bucket_items: 내년 버킷리스트와
  친구 제안, 우리 버킷리스트(KAN-53). 자세한 설명은 아래 버킷리스트 칸에 있어요.

user_id는 Supabase Auth가 정한 사용자 ID(토큰의 sub)예요.
"""

from datetime import UTC, date, datetime
from typing import Literal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.config import get_settings
from app.db import Base

NICKNAME_MAX_LENGTH = 20
CONSENT_TYPES = ("terms", "privacy", "push")


def utc_now() -> datetime:
    return datetime.now(UTC)


class Profile(Base):
    __tablename__ = "profiles"

    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    nickname: Mapped[str | None] = mapped_column(String(NICKNAME_MAX_LENGTH))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class Consent(Base):
    __tablename__ = "consents"
    __table_args__ = (
        CheckConstraint("type IN ('terms', 'privacy', 'push')", name="consents_type_check"),
        Index("consents_user_type_idx", "user_id", "type", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(20))
    policy_version: Mapped[str] = mapped_column(String(40))
    agreed: Mapped[bool] = mapped_column(Boolean)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


INVITE_CODE_LENGTH = 8

# 방 상태 6개(docs/linking-api.md). 순서는 흐름 순서예요.
ROOM_STATUSES = (
    "awaiting_submission",
    "analyzing",
    "reviewing",
    "recap_ready",
    "no_candidates",
    "analysis_failed",
)
SHOT_JOB_KIND = "shot_analysis"
JOB_KINDS = ("linking", "shots", SHOT_JOB_KIND)
JOB_STATUSES = ("queued", "processing", "succeeded", "failed")
CLIENT_PHOTO_ID_MAX_LENGTH = 200
VISIBILITY_VALUES = ("pending", "approved", "declined")
CONFIRMATION_VALUES = ("pending", "same_moment", "different_moment")
# 한 회차에 보여 주는 후보 수 상한. 처음엔 3개였는데, 달마다 같이 보낸 순간이 나오도록 24개로 늘렸어요(KAN-42, 12/5 결정).
MAX_CANDIDATES = 24
# 후보를 고를 때 달마다 먼저 챙기는 개수. 달마다 1등 → 달마다 2등 → 남는 자리는 점수 순(app/analysis.py pick_by_month).
CANDIDATES_PER_MONTH = 2


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (
        CheckConstraint(_in("status", ROOM_STATUSES), name="rooms_status_check"),
        CheckConstraint("capacity >= 2", name="rooms_capacity_check"),
        CheckConstraint("round >= 1", name="rooms_round_check"),
    )

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    # 하이픈 없이 대문자 8자로 저장해요. 화면에는 "K7Q2-MX9P"처럼 4자씩 나눠 보여 줘요.
    invite_code: Mapped[str] = mapped_column(String(INVITE_CODE_LENGTH), unique=True)
    created_by: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(30), default="awaiting_submission")
    capacity: Mapped[int] = mapped_column(SmallInteger)
    # 다시 고르기를 할 때마다 1씩 늘어요. 처음은 1.
    round: Mapped[int] = mapped_column(Integer, default=1)
    # 이번 회차의 분석 작업. 두 사람이 모두 제출하기 전에는 비어 있어요.
    # jobs와 서로 가리켜서(jobs.room_id ↔ rooms.job_id) 표를 다 만든 뒤 따로 연결해요(use_alter).
    job_id: Mapped[str | None] = mapped_column(
        Uuid(as_uuid=False),
        ForeignKey("jobs.id", ondelete="SET NULL", use_alter=True, name="rooms_job_id_fkey"),
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class RoomMember(Base):
    __tablename__ = "room_members"
    __table_args__ = (
        CheckConstraint("seat >= 1", name="room_members_seat_check"),
        UniqueConstraint("room_id", "seat", name="room_members_room_seat_key"),
        Index("room_members_user_idx", "user_id"),
    )

    room_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False),
        ForeignKey("rooms.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False),
        ForeignKey("profiles.user_id", ondelete="CASCADE"),
        primary_key=True,
    )
    seat: Mapped[int] = mapped_column(SmallInteger)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Photo(Base):
    __tablename__ = "photos"
    __table_args__ = (
        UniqueConstraint("room_id", "user_id", "client_photo_id", name="photos_room_user_client_key"),
        CheckConstraint("size_bytes > 0", name="photos_size_check"),
        ForeignKeyConstraint(
            ["room_id", "user_id"],
            ["room_members.room_id", "room_members.user_id"],
            ondelete="CASCADE",
            name="photos_member_fkey",
        ),
    )

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    room_id: Mapped[str] = mapped_column(Uuid(as_uuid=False))
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False))
    # 앱이 정한 사진 이름표(예: 기기 사진 ID). 같은 값으로 다시 올리면 새로 만들지 않아요.
    client_photo_id: Mapped[str] = mapped_column(String(CLIENT_PHOTO_ID_MAX_LENGTH))
    storage_path: Mapped[str] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(40))
    size_bytes: Mapped[int] = mapped_column(Integer)
    # 촬영 시각(UTC로 바꿔 저장). 모르면 비어 있어요. 위치 정보는 받지 않아요.
    captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 사람 마스크(흑백 PNG) Storage 경로. 앱이 안 보냈으면 비어 있어요(KAN-45, app/person_mask.py).
    person_mask_path: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Submission(Base):
    __tablename__ = "submissions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["room_id", "user_id"],
            ["room_members.room_id", "room_members.user_id"],
            ondelete="CASCADE",
            name="submissions_member_fkey",
        ),
    )

    room_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    # 제출한 회차. 다시 고르기(다음 PR)를 하면 누른 사람의 줄만 지우고 새로 제출해요.
    round: Mapped[int] = mapped_column(Integer)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class SubmissionPhoto(Base):
    __tablename__ = "submission_photos"
    __table_args__ = (
        ForeignKeyConstraint(
            ["room_id", "user_id"],
            ["submissions.room_id", "submissions.user_id"],
            ondelete="CASCADE",
            name="submission_photos_submission_fkey",
        ),
    )

    room_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    photo_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False),
        ForeignKey("photos.id", ondelete="CASCADE"),
        primary_key=True,
    )


class PhotoTimes(Base):
    """사진을 고르기 전에 받은 촬영 시각 목록(KAN-143, app/photo_times.py). 사진 없이 시각만 있어요."""

    __tablename__ = "photo_times"
    __table_args__ = (
        ForeignKeyConstraint(
            ["room_id", "user_id"],
            ["room_members.room_id", "room_members.user_id"],
            ondelete="CASCADE",
            name="photo_times_member_fkey",
        ),
    )

    room_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    # 1970년부터 센 분. 겹치는 값 없이 오름차순이에요.
    minutes: Mapped[list[int]] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    # 목록이 바뀐 횟수. 목록을 바꿔 가며 친구 시각을 알아내지 못하게 세어요.
    changes: Mapped[int] = mapped_column(Integer, default=1)
    agreed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class AnalysisConsent(Base):
    __tablename__ = "analysis_consents"
    __table_args__ = (
        ForeignKeyConstraint(
            ["room_id", "user_id"],
            ["room_members.room_id", "room_members.user_id"],
            ondelete="CASCADE",
            name="analysis_consents_member_fkey",
        ),
        Index("analysis_consents_room_user_idx", "room_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    room_id: Mapped[str] = mapped_column(Uuid(as_uuid=False))
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False))
    # 동의한 회차. 다시 고르기 뒤 다시 제출하면 새 회차로 한 줄 더 쌓여요.
    round: Mapped[int] = mapped_column(Integer)
    agreed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint(_in("kind", JOB_KINDS), name="jobs_kind_check"),
        CheckConstraint(_in("status", JOB_STATUSES), name="jobs_status_check"),
        CheckConstraint(
            "(kind = 'shot_analysis' AND shot_id IS NOT NULL AND room_id IS NULL AND round IS NULL) OR "
            "(kind <> 'shot_analysis' AND shot_id IS NULL AND room_id IS NOT NULL AND round IS NOT NULL)",
            name="jobs_subject_check",
        ),
        Index("jobs_shot_idx", "shot_id"),
        Index(
            "jobs_active_shot_idx", "shot_id", unique=True,
            postgresql_where=text("status IN ('queued', 'processing') AND shot_id IS NOT NULL"),
            sqlite_where=text("status IN ('queued', 'processing') AND shot_id IS NOT NULL"),
        ),
        Index("jobs_room_idx", "room_id"),
        # 분석 워커가 기다리는 작업을 찾을 때 써요(KAN-43, migrations/0006).
        Index(
            "jobs_queued_idx",
            "kind",
            "created_at",
            postgresql_where=text("status = 'queued'"),
            sqlite_where=text("status = 'queued'"),
        ),
    )

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    room_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("rooms.id", ondelete="CASCADE"))
    round: Mapped[int | None] = mapped_column(Integer)
    shot_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("shots.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20), default="linking")
    status: Mapped[str] = mapped_column(String(20), default="queued")
    progress_done: Mapped[int | None] = mapped_column(Integer)
    progress_total: Mapped[int | None] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(String(60))
    error_retryable: Mapped[bool | None] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Candidate(Base):
    __tablename__ = "candidates"
    __table_args__ = (Index("candidates_room_round_idx", "room_id", "round"),)

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    room_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("rooms.id", ondelete="CASCADE"))
    round: Mapped[int] = mapped_column(Integer)
    job_id: Mapped[str | None] = mapped_column(Uuid(as_uuid=False), ForeignKey("jobs.id", ondelete="SET NULL"))
    # 순간이 있었던 날(한국 시각 기준 날짜)
    event_date: Mapped[date] = mapped_column(Date)
    # 화면 문구용. 분석이 종류를 구분하지 못하면 비어 있고, 응답의 match는 null이에요.
    match_kind: Mapped[str | None] = mapped_column(String(40))
    # 두 사람 사진의 촬영 시각 차이 중 가장 작은 값(분)
    time_gap_minutes: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class CandidatePhoto(Base):
    __tablename__ = "candidate_photos"

    candidate_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("candidates.id", ondelete="CASCADE"), primary_key=True
    )
    photo_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("photos.id", ondelete="CASCADE"), primary_key=True
    )


class CandidateResponse(Base):
    __tablename__ = "candidate_responses"
    __table_args__ = (
        CheckConstraint(_in("visibility", VISIBILITY_VALUES), name="candidate_responses_visibility_check"),
        CheckConstraint(_in("confirmation", CONFIRMATION_VALUES), name="candidate_responses_confirmation_check"),
        ForeignKeyConstraint(
            ["room_id", "user_id"],
            ["room_members.room_id", "room_members.user_id"],
            ondelete="CASCADE",
            name="candidate_responses_member_fkey",
        ),
    )

    candidate_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("candidates.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    room_id: Mapped[str] = mapped_column(Uuid(as_uuid=False))
    # 이 후보에 들어간 내 사진을 친구에게 보여 줄지. pending, approved, declined
    visibility: Mapped[str] = mapped_column(String(20), default="pending")
    # 같은 순간이 맞는지. pending, same_moment, different_moment
    confirmation: Mapped[str] = mapped_column(String(20), default="pending")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


# --- 푸시 알림과 방 닫힘 (KAN-48) ---

PUSH_PLATFORMS = ("ios", "android")
PUSH_TOKEN_MAX_LENGTH = 200
# 방이 닫힌 까닭. left: 친구가 방 나가기, account_deleted: 친구가 계정 삭제
CLOSURE_REASONS = ("left", "account_deleted")


class PushToken(Base):
    __tablename__ = "push_tokens"
    __table_args__ = (
        CheckConstraint(_in("platform", PUSH_PLATFORMS), name="push_tokens_platform_check"),
        Index("push_tokens_user_idx", "user_id"),
    )

    # 휴대폰 한 대의 토큰. 같은 휴대폰에서 다른 계정으로 로그인하면 줄의 주인(user_id)만 바뀌어요.
    token: Mapped[str] = mapped_column(String(PUSH_TOKEN_MAX_LENGTH), primary_key=True)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    platform: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class RoomClosure(Base):
    __tablename__ = "room_closures"
    __table_args__ = (
        CheckConstraint(_in("reason", CLOSURE_REASONS), name="room_closures_reason_check"),
        Index("room_closures_user_idx", "user_id"),
    )

    # 방 줄은 이미 지워져서 rooms를 가리키지 않아요(외래 키 없음).
    room_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    # 남은 사람. 이 사람이 나중에 계정을 지우면 이 줄도 같이 지워져요.
    user_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("profiles.user_id", ondelete="CASCADE"), primary_key=True
    )
    reason: Mapped[str] = mapped_column(String(20))
    closed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


# --- 저장만 했던 올해 (KAN-57) ---

ShotStatus = Literal["queued", "analyzing", "done", "failed"]
ShotDecision = Literal["next_year", "done", "past"]
ShotActionType = Literal[
    "VISIT", "EAT", "EXPERIENCE", "TRAVEL", "STAY", "WATCH",
    "BUY", "LEARN", "ACHIEVE", "APPLY", "DO", "OTHER",
]
SHOT_TEXT_MAX_LENGTH = 200
# 앱이 고르게 보여 주는 제목 후보 수(KAN-59). 모델이 점수 높은 순으로 줘요.
SHOT_TITLE_CANDIDATES = 3


class Shot(Base):
    __tablename__ = "shots"
    __table_args__ = (
        UniqueConstraint("user_id", "client_shot_id", name="shots_user_client_key"),
        CheckConstraint("status IN ('queued', 'analyzing', 'done', 'failed')", name="shots_status_check"),
        CheckConstraint("decision IN ('next_year', 'done', 'past')", name="shots_decision_check"),
        CheckConstraint(
            "action_type IN ('VISIT', 'EAT', 'EXPERIENCE', 'TRAVEL', 'STAY', 'WATCH', "
            "'BUY', 'LEARN', 'ACHIEVE', 'APPLY', 'DO', 'OTHER')",
            name="shots_action_type_check",
        ),
        CheckConstraint("p_skip BETWEEN 0 AND 1", name="shots_p_skip_check"),
    )

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    client_shot_id: Mapped[str] = mapped_column(String(CLIENT_PHOTO_ID_MAX_LENGTH))
    # 아이폰이 글자만 올린 캡처(KAN-128)는 이미지가 없어서 둘 다 비어 있어요.
    storage_path: Mapped[str | None] = mapped_column(String(300))
    content_type: Mapped[str | None] = mapped_column(String(40))
    # 아이폰이 읽은 글자 {"w", "h", "lines"}(0014). 분석을 기다리는 동안만 두고, 성공이든 실패든 끝나면 비워요.
    ocr: Mapped[dict | None] = mapped_column(
        JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")
    )
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[ShotStatus] = mapped_column(String(20), default="queued", server_default="queued")
    error_code: Mapped[str | None] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, server_default=func.now()
    )

    target: Mapped[str | None] = mapped_column(Text)
    activity: Mapped[str | None] = mapped_column(Text)
    action_type: Mapped[ShotActionType | None] = mapped_column(String(20))
    category_id: Mapped[str | None] = mapped_column(String(40))
    category_version: Mapped[int | None] = mapped_column(Integer)
    p_skip: Mapped[float | None] = mapped_column(Float)
    model_hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # 모델이 고른 제목 후보(최대 3개, 점수순). 첫 값은 보통 target과 같아요(0012).
    title_candidates: Mapped[list[str]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), default=list, server_default=text("'[]'")
    )

    user_title: Mapped[str | None] = mapped_column(String(SHOT_TEXT_MAX_LENGTH))
    user_activity: Mapped[str | None] = mapped_column(String(SHOT_TEXT_MAX_LENGTH))
    user_restored: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    decision: Mapped[ShotDecision | None] = mapped_column(String(20))

    def apply_analysis_result(
        self,
        *,
        target: str | None,
        activity: str | None,
        action_type: ShotActionType | None,
        category_id: str | None,
        category_version: int | None,
        p_skip: float,
        hide_threshold: float | None = None,
        title_candidates: tuple[str, ...] | list[str] = (),
        hide_without_title: bool | None = None,
    ) -> None:
        """분석이 성공하면 모델 결과만 바꿔요. 사용자가 고친 값은 그대로 둬요."""
        if hide_threshold is None:
            hide_threshold = get_settings().hide_threshold()
        if hide_without_title is None:
            hide_without_title = get_settings().hide_without_title()
        self.target = (target or "").strip() or None
        # gp2-v1(KAN-130)은 제목 구간이 기준을 못 넘으면 제목 없이 와요. 그런 캡처는 숨겨요.
        self.model_hidden = p_skip >= hide_threshold or (hide_without_title and self.target is None)
        candidates: list[str] = []
        for value in ([self.target] if self.target else []) + list(title_candidates):
            value = (value or "").strip()[:SHOT_TEXT_MAX_LENGTH]
            if value and value not in candidates:
                candidates.append(value)
        self.title_candidates = candidates[:SHOT_TITLE_CANDIDATES]
        # 보여 주는 캡처인데 모델이 "제목 없음"을 골랐으면 1등 후보를 제목으로 써요(n2-v1, final-ens-v1).
        # 12/12 실험에서 이렇게 하면 제목 정답이 늘고 숨김 판단은 그대로였어요. gp2-v1은 위에서 숨겨서 여기 오지 않아요.
        if self.target is None and not self.model_hidden and self.title_candidates:
            self.target = self.title_candidates[0]
        self.activity = (activity or "").strip() or None
        self.action_type = action_type
        self.category_id = category_id
        self.category_version = category_version
        self.p_skip = p_skip
        self.status = "done"
        self.error_code = None


Index("shots_user_saved_idx", Shot.user_id, Shot.saved_at.desc(), Shot.id.desc())


# --- 내년 버킷리스트 (KAN-53) ---
# - bucket_items: 내 버킷 항목 하나당 한 줄. 캡처에서 만들었으면 bucket_item_shots에 캡처가 붙어요.
# - bucket_item_shots: 항목에 붙은 캡처 한 장당 한 줄. 캡처 한 장은 항목 하나에만 붙어요.
# - bucket_proposals: 친구에게 "같이 하자"고 보낸 제안 하나당 한 줄. 상태는 pending, accepted, later.
# - bucket_proposal_items: 제안에 담은 내 항목 하나당 한 줄.
# - shared_bucket_items: 두 사람의 우리 버킷리스트 항목. (user_a, user_b)는 ID가 작은 사람이 a예요.
#   제목과 분류는 들어갈 때 복사해 둬서, 원래 항목을 지워도 우리 버킷리스트에는 남아요.

BucketProposalStatus = Literal["pending", "accepted", "later"]
SharedBucketReason = Literal["both_saved", "proposed"]
BUCKET_TITLE_MAX_LENGTH = 200
BUCKET_MESSAGE_MAX_LENGTH = 200


class BucketItem(Base):
    __tablename__ = "bucket_items"
    __table_args__ = (Index("bucket_items_user_idx", "user_id", "created_at"),)

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(BUCKET_TITLE_MAX_LENGTH))
    done: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, server_default=func.now()
    )


class BucketItemShot(Base):
    __tablename__ = "bucket_item_shots"
    __table_args__ = (UniqueConstraint("shot_id", name="bucket_item_shots_shot_key"),)

    item_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("bucket_items.id", ondelete="CASCADE"), primary_key=True
    )
    shot_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("shots.id", ondelete="CASCADE"), primary_key=True)


class BucketProposal(Base):
    __tablename__ = "bucket_proposals"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'accepted', 'later')", name="bucket_proposals_status_check"),
        Index("bucket_proposals_from_idx", "from_user_id", "to_user_id"),
        Index("bucket_proposals_to_idx", "to_user_id", "from_user_id"),
    )

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    from_user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    to_user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    message: Mapped[str | None] = mapped_column(String(BUCKET_MESSAGE_MAX_LENGTH))
    status: Mapped[BucketProposalStatus] = mapped_column(String(20), default="pending", server_default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, server_default=func.now())
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BucketProposalItem(Base):
    __tablename__ = "bucket_proposal_items"

    proposal_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("bucket_proposals.id", ondelete="CASCADE"), primary_key=True
    )
    item_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("bucket_items.id", ondelete="CASCADE"), primary_key=True
    )


class SharedBucketItem(Base):
    __tablename__ = "shared_bucket_items"
    __table_args__ = (
        CheckConstraint("user_a < user_b", name="shared_bucket_items_pair_check"),
        CheckConstraint("reason IN ('both_saved', 'proposed')", name="shared_bucket_items_reason_check"),
        # 같은 항목이 두 번 들어가지 않게 막아요. proposed는 "item:<항목 ID>", both_saved는 "title:<맞춘 제목>"이에요.
        UniqueConstraint("user_a", "user_b", "source_key", name="shared_bucket_items_source_key"),
    )

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    user_a: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    user_b: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    source_key: Mapped[str] = mapped_column(String(260))
    title: Mapped[str] = mapped_column(String(BUCKET_TITLE_MAX_LENGTH))
    category_id: Mapped[str | None] = mapped_column(String(40))
    reason: Mapped[SharedBucketReason] = mapped_column(String(20))
    done_by_a: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    done_by_b: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, server_default=func.now())


class ShareLink(Base):
    """회고 공유 링크 (KAN-78, app/share.py). 방에 사는 링크는 하나예요. 방의 모든 사람이 동의해야 열려요."""

    __tablename__ = "share_links"
    __table_args__ = (Index("share_links_room_idx", "room_id"),)

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    room_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("rooms.id", ondelete="CASCADE"))
    # 추측할 수 없는 43자(256비트) 문자열. 주소 /s/{token}에 들어가요.
    token: Mapped[str] = mapped_column(String(64), unique=True)
    created_by: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ShareLinkConsent(Base):
    __tablename__ = "share_link_consents"

    link_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("share_links.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False), ForeignKey("profiles.user_id", ondelete="CASCADE"), primary_key=True
    )
    consented_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
