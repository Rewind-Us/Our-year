"""방(room) API: 방 만들기, 초대 미리보기, 초대 코드로 참여, 방 조회.

방은 친구와 같이 쓰는 공간이에요. 정원은 설정값 ROOM_CAPACITY(첫 베타는 2명)이고, 방을 만들 때 방마다 저장해요. 흐름은 이래요.

    우경: POST /rooms                    → 방과 초대 코드 "K7Q2-MX9P"가 생겨요. 우경은 1번 자리.
    우경: 초대 링크를 민지에게 보내요(링크 안에 초대 코드).
    민지: GET /invites/K7Q2-MX9P         → 로그인 전에도 "우경님이 초대했어요" 미리보기(02.5).
    민지: 로그인, 동의, 닉네임
    민지: POST /rooms/{id}/join          → 민지는 2번 자리. 방이 꽉 찼어요.
    둘 다: GET /rooms/{id}               → 참여자 두 명과 방 상태.

그 뒤 사진 올리기와 제출은 app/photos.py, 분석 작업 조회는 app/jobs.py에 있어요.

방을 만들거나 들어가려면 약관 동의와 닉네임을 먼저 마쳐야 해요(GET /me의 두 값이 false).
사진 분석 동의는 방마다 사진 제출 API에서 받아요.
"""

import secrets
import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.analysis import as_utc, expire_stale_analysis, utc_now
from app import demo_reviewer
from app.auth import CurrentUser, get_current_user
from app.config import Settings, get_settings
from app.db import get_session
from app.me import onboarding_state
from app.push import friend_joined, notify_after_commit
from app.models import INVITE_CODE_LENGTH, Job, Profile, Room, RoomClosure, RoomMember, Submission
from app.worker_wake import prewarm_worker, wake_worker

# 헷갈리는 글자(0과 O, 1과 I와 L)를 뺀 31글자. 8자리면 경우의 수가 약 8,500억 개라 맞혀서 들어오기 어려워요.
INVITE_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
OWNER_SEAT = 1

router = APIRouter(tags=["rooms"])

CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


# --- 초대 코드 ---


def new_invite_code() -> str:
    return "".join(secrets.choice(INVITE_CODE_ALPHABET) for _ in range(INVITE_CODE_LENGTH))


def normalize_invite_code(raw: str) -> str | None:
    """사람이 입력한 코드를 저장 형태로 바꿔요. "k7q2-mx9p", "K7Q2 MX9P" → "K7Q2MX9P". 형식이 틀리면 None."""
    code = raw.strip().upper().replace("-", "").replace(" ", "")
    if len(code) != INVITE_CODE_LENGTH or any(ch not in INVITE_CODE_ALPHABET for ch in code):
        return None
    return code


def display_invite_code(code: str) -> str:
    """ "K7Q2MX9P" → "K7Q2-MX9P" (읽고 따라 치기 쉽게 4자씩)."""
    return f"{code[:4]}-{code[4:]}"


# --- 요청과 응답 모양 ---


class MemberState(BaseModel):
    user_id: str
    nickname: str | None
    seat: int = Field(description="1은 방을 만든 사람, 2부터는 들어온 순서")
    is_me: bool
    submission_status: Literal["pending", "submitted"] = Field(description="pending은 아직 안 냄, submitted는 냄")
    joined_at: datetime


class RoomResponse(BaseModel):
    id: str
    status: str = Field(description="awaiting_submission, analyzing, reviewing, recap_ready, no_candidates, analysis_failed")
    invite_code: str
    capacity: int
    viewer_id: str
    round: int = Field(description="다시 고르기를 할 때마다 1씩 늘어요. 처음은 1")
    job_id: str | None = Field(description="이번 회차의 분석 작업. 두 사람이 모두 제출하기 전에는 null")
    members: list[MemberState]
    created_at: datetime
    partner_left: bool = Field(
        default=False,
        description="친구가 앨범을 나갔거나 계정을 지웠으면 true. 앨범과 내 사진은 남고, 더는 바꿀 수 없어요(12/10 대흠 결정)",
    )


class InvitePreview(BaseModel):
    room_id: str
    invite_code: str
    owner_nickname: str | None
    member_count: int
    capacity: int
    is_full: bool


class JoinRequest(BaseModel):
    invite_code: str


# --- 오류 ---


def _error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def _room_not_found() -> HTTPException:
    return _error(status.HTTP_404_NOT_FOUND, "room_not_found", "방을 찾을 수 없어요.")


def missing_room(session: Session, room_id: str, user_id: str) -> HTTPException:
    """방 줄이 없을 때의 오류. room_closures에 내 줄이 남아 있으면 410 room_closed, 아니면 404 room_not_found(KAN-48).

    12/10부터는 친구가 나가도 방이 남아서(대흠 결정) 보통은 404예요. 410은 12/10 전에 닫힌 방에만 남아 있어요.
    앱은 둘 다 "이 방은 더 이상 볼 수 없어요"로 보고 목록에서 빼요.
    """
    closure = session.get(RoomClosure, (room_id, user_id))
    if closure is None:
        return _room_not_found()
    return HTTPException(
        status_code=status.HTTP_410_GONE,
        detail={"code": "room_closed", "message": "이 방은 더 이상 볼 수 없어요.", "reason": closure.reason},
    )


def partner_left(session: Session, room_id: str, user_id: str) -> bool:
    """친구가 이 방을 나갔는지. 남은 사람에게 room_closures 한 줄이 남아 있으면 나간 거예요(12/10 대흠 결정)."""
    return session.get(RoomClosure, (room_id, user_id)) is not None


def ensure_partner_present(session: Session, room_id: str, user_id: str) -> None:
    """친구가 나간 방은 보기만 할 수 있어요. 사진 올리기, 제출, 공개·확인 답, 다시 고르기를 막아요."""
    if partner_left(session, room_id, user_id):
        raise _error(status.HTTP_409_CONFLICT, "partner_left", "친구가 앨범을 나가서 더는 바꿀 수 없어요.")


def _not_room_member() -> HTTPException:
    # 계약 문서(docs/linking-api.md)는 not_a_member라고 적었지만, 이미 앱이 not_room_member를 써서 그대로 둬요.
    return _error(status.HTTP_403_FORBIDDEN, "not_room_member", "이 방에 참여한 사람만 볼 수 있어요.")


def _invite_not_found() -> HTTPException:
    # 방이 없을 때와 코드가 틀렸을 때 같은 답을 줘서, 코드를 하나씩 넣어 보며 방을 찾기 어렵게 해요.
    return _error(
        status.HTTP_404_NOT_FOUND,
        "invite_not_found",
        "초대 코드를 찾을 수 없어요. 링크를 다시 확인해 주세요.",
    )


def _room_full() -> HTTPException:
    return _error(status.HTTP_409_CONFLICT, "room_full", "방이 꽉 찼어요.")


def _require_onboarded(session: Session, user_id: str) -> None:
    needs_consent, needs_profile = onboarding_state(session, user_id)
    if needs_consent:
        raise _error(status.HTTP_403_FORBIDDEN, "consent_required", "약관에 먼저 동의해 주세요.")
    if needs_profile:
        raise _error(status.HTTP_403_FORBIDDEN, "profile_required", "닉네임을 먼저 정해 주세요.")


# --- DB 읽기 ---


def _members(session: Session, room_id: str) -> list[tuple[RoomMember, Profile | None]]:
    rows = session.execute(
        select(RoomMember, Profile)
        .join(Profile, Profile.user_id == RoomMember.user_id, isouter=True)
        .where(RoomMember.room_id == room_id)
        .order_by(RoomMember.seat)
    ).all()
    return [(member, profile) for member, profile in rows]


def _member_count(session: Session, room_id: str) -> int:
    return session.scalar(select(func.count()).select_from(RoomMember).where(RoomMember.room_id == room_id)) or 0


def _is_member(session: Session, room_id: str, user_id: str) -> bool:
    return session.get(RoomMember, (room_id, user_id)) is not None


def _submitted_user_ids(session: Session, room_id: str) -> set[str]:
    return set(session.scalars(select(Submission.user_id).where(Submission.room_id == room_id)))


def _room_response(
    room: Room,
    viewer_id: str,
    members: list[tuple[RoomMember, Profile | None]],
    submitted: set[str],
    left: bool = False,
) -> RoomResponse:
    return RoomResponse(
        id=room.id,
        status=room.status,
        invite_code=display_invite_code(room.invite_code),
        capacity=room.capacity,
        viewer_id=viewer_id,
        round=room.round,
        job_id=room.job_id,
        members=[
            MemberState(
                user_id=member.user_id,
                nickname=profile.nickname if profile else None,
                seat=member.seat,
                is_me=member.user_id == viewer_id,
                submission_status="submitted" if member.user_id in submitted else "pending",
                joined_at=member.joined_at,
            )
            for member, profile in members
        ],
        created_at=room.created_at,
        partner_left=left,
    )


def _build_room(session: Session, room: Room, viewer_id: str) -> RoomResponse:
    return _room_response(
        room,
        viewer_id,
        _members(session, room.id),
        _submitted_user_ids(session, room.id),
        partner_left(session, room.id, viewer_id),
    )


# --- API ---


@router.get("/rooms", response_model=list[RoomResponse])
def list_rooms(user: CurrentUserDep, session: SessionDep) -> list[RoomResponse]:
    """내가 참여한 방을 가입한 순서의 역순으로 돌려줘요."""
    own_rooms = select(RoomMember.room_id).where(RoomMember.user_id == user.id)
    rooms = session.scalars(
        select(Room)
        .join(RoomMember, RoomMember.room_id == Room.id)
        .where(RoomMember.user_id == user.id)
        .order_by(RoomMember.joined_at.desc(), Room.id)
    ).all()
    if not rooms:
        return []

    members: dict[str, list[tuple[RoomMember, Profile | None]]] = {room.id: [] for room in rooms}
    for member, profile in session.execute(
        select(RoomMember, Profile)
        .join(Profile, Profile.user_id == RoomMember.user_id, isouter=True)
        .where(RoomMember.room_id.in_(own_rooms))
        .order_by(RoomMember.seat)
    ):
        if member.room_id in members:
            members[member.room_id].append((member, profile))

    submitted: dict[str, set[str]] = {room.id: set() for room in rooms}
    for room_id, user_id in session.execute(
        select(Submission.room_id, Submission.user_id).where(Submission.room_id.in_(own_rooms))
    ):
        if room_id in submitted:
            submitted[room_id].add(user_id)

    left = set(session.scalars(select(RoomClosure.room_id).where(RoomClosure.user_id == user.id)))
    return [
        _room_response(room, user.id, members[room.id], submitted[room.id], room.id in left) for room in rooms
    ]


@router.post("/rooms", response_model=RoomResponse, status_code=status.HTTP_201_CREATED)
def create_room(user: CurrentUserDep, session: SessionDep, settings: SettingsDep) -> RoomResponse:
    """방을 만들고 초대 코드를 받아요. 만든 사람은 1번 자리에 바로 들어가요."""
    _require_onboarded(session, user.id)
    # 미리 확인해도, 다른 요청이 같은 순간 같은 코드로 방을 만들면 DB의 unique 제약에 걸려요.
    # 그때는 500 대신 새 코드로 다시 만들어요. 다섯 번 연속 겹칠 일은 사실상 없지만, 생기면 503이에요.
    for _ in range(5):
        code = new_invite_code()
        if session.scalar(select(Room.id).where(Room.invite_code == code)) is not None:
            continue
        room = Room(
            id=str(uuid.uuid4()),
            invite_code=code,
            created_by=user.id,
            status="awaiting_submission",
            capacity=settings.room_capacity,
            round=1,
        )
        session.add(room)
        try:
            session.flush()
        except IntegrityError:
            session.rollback()
            continue
        session.add(RoomMember(room_id=room.id, user_id=user.id, seat=OWNER_SEAT))
        demo_reviewer.join_new_room(session, room, user.id, OWNER_SEAT + 1)  # 심사 계정만(KAN-85)
        session.commit()
        return _build_room(session, room, user.id)
    raise _error(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "invite_code_busy",
        "잠시 후 다시 시도해 주세요.",
    )


@router.get("/invites/{invite_code}", response_model=InvitePreview)
def preview_invite(invite_code: str, session: SessionDep) -> InvitePreview:
    """초대 미리보기(02.5). 로그인 없이 볼 수 있어서 닉네임과 자리 수만 보여 줘요."""
    code = normalize_invite_code(invite_code)
    room = session.scalar(select(Room).where(Room.invite_code == code)) if code else None
    if room is None:
        raise _invite_not_found()
    owner = session.get(Profile, room.created_by)
    count = _member_count(session, room.id)
    return InvitePreview(
        room_id=room.id,
        invite_code=display_invite_code(room.invite_code),
        owner_nickname=owner.nickname if owner else None,
        member_count=count,
        capacity=room.capacity,
        is_full=count >= room.capacity,
    )


@router.post("/rooms/{room_id}/join", response_model=RoomResponse)
def join_room(room_id: uuid.UUID, body: JoinRequest, user: CurrentUserDep, session: SessionDep) -> RoomResponse:
    """초대 코드로 방에 들어가요. 이미 들어와 있으면 오류 없이 방 정보를 그대로 돌려줘요."""
    _require_onboarded(session, user.id)
    code = normalize_invite_code(body.invite_code)
    room = session.get(Room, str(room_id))
    if room is None or code is None or not secrets.compare_digest(room.invite_code, code):
        raise _invite_not_found()

    # 두 사람이 거의 동시에 같은 자리 번호에 앉으려 하면 DB가 한 명만 받아요.
    # 밀려난 사람은 자리 수를 다시 세고 다음 자리로 한 번 더 시도해요.
    for _ in range(3):
        if _is_member(session, room.id, user.id):  # 이미 들어와 있거나, 같은 사람이 버튼을 두 번 누른 경우
            return _build_room(session, room, user.id)
        # 친구가 나간 방(회고까지 간 방)에는 새 사람이 들어올 수 없어요.
        if session.scalar(select(RoomClosure.room_id).where(RoomClosure.room_id == room.id).limit(1)):
            raise _room_full()
        count = _member_count(session, room.id)
        if count >= room.capacity:
            raise _room_full()
        # 비어 있는 가장 작은 자리 번호. 우경(1) 다음은 2예요. 분석 전에 1번 자리 사람이 나가면 1번이 비어요.
        taken = set(session.scalars(select(RoomMember.seat).where(RoomMember.room_id == room.id)))
        seat = next(n for n in range(1, room.capacity + 1) if n not in taken)
        # 커밋되면 먼저 들어와 있던 사람에게 "친구가 들어왔어요" 푸시(KAN-129). 자리 다툼에 밀려 롤백되면 안 보내요.
        others = list(session.scalars(select(RoomMember.user_id).where(RoomMember.room_id == room.id)))
        me = session.get(Profile, user.id)
        session.add(RoomMember(room_id=room.id, user_id=user.id, seat=seat))
        notify_after_commit(session, others, friend_joined(room.id, me.nickname if me else None))
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            continue
        return _build_room(session, room, user.id)
    raise _room_full()


@router.get("/rooms/{room_id}", response_model=RoomResponse)
def read_room(
    room_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    user: CurrentUserDep,
    session: SessionDep,
    settings: SettingsDep,
) -> RoomResponse:
    """방 정보. 방에 들어간 두 사람만 볼 수 있어요. 분석이 너무 오래 멈춰 있으면 여기서 analysis_failed로 바꿔요."""
    room = session.get(Room, str(room_id))
    if room is None:
        raise missing_room(session, str(room_id), user.id)
    if not _is_member(session, room.id, user.id):
        raise _not_room_member()
    expire_if_stale(session, room, settings)
    if waiting_too_long(session, room, settings):
        background_tasks.add_task(wake_worker)
    response = _build_room(session, room, user.id)
    if settings.analysis_runner == "worker" and _only_my_photos_left(response):
        # 이제 사진을 고를 테니 워커를 미리 켜요. 앱은 「제출하기」를 눌러야 사진을 올려서, 그때 켜면 모델을 기다리게 돼요(KAN-142).
        background_tasks.add_task(prewarm_worker)
    return response


def _only_my_photos_left(room: RoomResponse) -> bool:
    """친구는 모두 제출했고 나만 남은 방인지. 내가 제출하면 바로 분석이 시작돼요."""
    return (
        room.status == "awaiting_submission"
        and not room.partner_left
        and len(room.members) == room.capacity
        and all((member.submission_status == "pending") == member.is_me for member in room.members)
    )


# 작업이 이만큼(초) 넘게 줄에서 기다리면 워커가 꺼져 있다고 보고 다시 켜요(KAN-47).
WAKE_AGAIN_AFTER_SECONDS = 30


def waiting_too_long(session: Session, room: Room, settings: Settings) -> bool:
    """워커가 막 끝나는 순간에 작업이 들어오면 켜기를 놓칠 수 있어요. 방을 볼 때 한 번 더 켜요."""
    if settings.analysis_runner != "worker" or room.status != "analyzing" or room.job_id is None:
        return False
    job = session.get(Job, room.job_id)
    if job is None or job.status != "queued":
        return False
    return (utc_now() - as_utc(job.created_at)).total_seconds() >= WAKE_AGAIN_AFTER_SECONDS


def expire_if_stale(session: Session, room: Room, settings: Settings) -> None:
    """분석 중인 방이면 방 줄을 잠그고 다시 읽어, 멈춘 분석을 실패로 바꿔요(app/analysis.py)."""
    if room.status != "analyzing":
        return
    session.refresh(room, with_for_update=True)
    if expire_stale_analysis(
        session, room, settings.analysis_timeout_seconds, settings.analysis_queue_timeout_seconds
    ):
        session.commit()
