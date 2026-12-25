"""공개 승인, 같은 순간 확인, 회고 API (KAN-41).

분석이 끝나 방이 reviewing이 되면 후보(최대 24개)가 생겨요. 후보마다 두 사람이 차례로 정해요.

    1. 공개 승인   PUT /rooms/{id}/visibility                     내 사진을 친구에게 보여 줄지(approved / declined)
    2. 같은 순간   PUT /rooms/{id}/candidates/{cid}/confirmation  두 사람 모두 공개한 후보만. same_moment / different_moment
    3. 회고        GET /rooms/{id}/recap                          두 사람 모두 same_moment인 후보만

후보 상태(candidate_status)는 저장하지 않고 두 사람의 답(candidate_responses)에서 계산해요.

    누군가 declined                       → excluded(not_shared). 거절한 사람의 친구에게는 후보가 아예 안 보여요.
    누군가 공개 pending                    → awaiting_visibility
    누군가 different_moment               → excluded(different_moment)
    모두 same_moment                      → confirmed (회고에 들어가요)
    그 밖(확인 pending이 남음)             → awaiting_confirmation

모든 후보가 confirmed나 excluded가 되면 방이 recap_ready(confirmed 1개 이상) 또는 no_candidates가 돼요.
공개를 거두거나 다시 공개하면 방 상태를 다시 계산해요.

지켜야 할 것
- 친구 사진은 두 사람이 모두 approved인 후보에서만 응답에 들어가요. 그 전에는 사진 ID, 미리보기 경로, 촬영 시각 모두 없어요.
- 미리보기(GET /rooms/{id}/photos/{photo_id}/preview)도 같은 기준이에요. 내 사진이거나, 두 사람이 모두 공개한 후보에 든 사진만 줘요.
  보여 줄 수 없는 사진은 있는지조차 알 수 없게 404 photo_not_found예요.
- 파일은 올릴 때 EXIF(위치 등)를 지워서 저장했어요(app/image_meta.py).
- 방 참여자가 아니면 모두 403 not_room_member.
"""

import uuid
from collections import defaultdict
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import demo_reviewer
from app.analysis import as_utc
from app.auth import CurrentUser, get_current_user
from app.db import get_session
from app.image_resize import shrink_image
from app.models import Candidate, CandidatePhoto, CandidateResponse, Photo, Profile, Room, RoomMember
from app.photo_times import delete_photo_times
from app.photos import _require_member_room
from app.push import friend_reviewed, notify_after_commit, recap_ready
from app.rooms import _error, ensure_partner_present
from app.storage import PhotoStorage, StorageError, get_photo_storage

router = APIRouter(tags=["candidates"])

CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
SessionDep = Annotated[Session, Depends(get_session)]
StorageDep = Annotated[PhotoStorage, Depends(get_photo_storage)]

# 공개 여부를 바꿀 수 있는 방 상태. 회고가 나온 뒤(recap_ready)나 모두 제외된 뒤(no_candidates)에도 거두거나 다시 공개할 수 있어요.
REVIEW_STATES = ("reviewing", "recap_ready", "no_candidates")


# --- 응답 모양 ---


class Match(BaseModel):
    kind: str
    time_gap_minutes: int | None


class CandidatePhotoOut(BaseModel):
    user_id: str
    photo_id: str
    captured_at: datetime | None
    preview_url: str


class CandidateOut(BaseModel):
    candidate_id: str
    candidate_status: Literal["awaiting_visibility", "awaiting_confirmation", "confirmed", "excluded"]
    event_date: date
    match: Match | None
    viewer_owned_photos: list[CandidatePhotoOut] = Field(description="이 후보에 든 내 사진")
    photos: list[CandidatePhotoOut] = Field(description="두 사람이 모두 공개한 뒤에만 두 사람의 사진. 그 전에는 빈 목록")
    viewer_visibility: Literal["pending", "approved", "declined"]
    partner_visibility: Literal["pending", "approved"]
    viewer_confirmation: Literal["pending", "same_moment", "different_moment"]
    partner_confirmation: Literal["pending", "same_moment", "different_moment"]
    exclusion_reason: Literal["not_shared", "different_moment"] | None


class CandidateList(BaseModel):
    room_id: str
    round: int
    items: list[CandidateOut]


class RecapItem(BaseModel):
    candidate_id: str
    event_date: date
    match: Match | None
    photos: list[CandidatePhotoOut]


class Recap(BaseModel):
    room_id: str
    round: int
    items: list[RecapItem]


class VisibilityItem(BaseModel):
    candidate_id: str
    approved: bool


class VisibilityRequest(BaseModel):
    items: list[VisibilityItem] = Field(max_length=50)


class ConfirmationRequest(BaseModel):
    decision: Literal["same_moment", "different_moment"]


# --- 오류 ---


def _invalid_room_state() -> Exception:
    return _error(
        status.HTTP_409_CONFLICT, "invalid_room_state", "지금은 이 요청을 할 수 없어요. 방을 다시 불러와 주세요."
    )


def _candidate_not_found() -> Exception:
    return _error(status.HTTP_404_NOT_FOUND, "candidate_not_found", "후보를 찾을 수 없어요. 목록을 다시 불러와 주세요.")


# --- 후보 상태 계산 ---


class CandidateState:
    """후보 하나와 참여자들의 답을 모아 상태를 계산해요."""

    def __init__(self, candidate: Candidate, responses: dict[str, CandidateResponse], photos: list[Photo]):
        self.candidate = candidate
        self.responses = responses
        self.photos = photos

    @property
    def visibilities(self) -> list[str]:
        return [r.visibility for r in self.responses.values()]

    @property
    def confirmations(self) -> list[str]:
        return [r.confirmation for r in self.responses.values()]

    @property
    def all_approved(self) -> bool:
        return all(v == "approved" for v in self.visibilities)

    def status(self) -> tuple[str, str | None]:
        """(candidate_status, exclusion_reason)"""
        if "declined" in self.visibilities:
            return "excluded", "not_shared"
        if "pending" in self.visibilities:
            return "awaiting_visibility", None
        if "different_moment" in self.confirmations:
            return "excluded", "different_moment"
        if all(c == "same_moment" for c in self.confirmations):
            return "confirmed", None
        return "awaiting_confirmation", None

    def is_final(self) -> bool:
        return self.status()[0] in ("confirmed", "excluded")

    def hidden_from(self, viewer_id: str) -> bool:
        """친구가 공개를 거절하거나 거둔 후보는 나에게 없는 것처럼 보여요(2026-12-02 결정)."""
        return any(user_id != viewer_id and r.visibility == "declined" for user_id, r in self.responses.items())

    def partner_value(self, viewer_id: str, field: str) -> str:
        """친구(들)의 답 하나로 모아요. 친구가 여럿이면 하나라도 남았으면 pending, 하나라도 다르면 different_moment."""
        values = [getattr(r, field) for user_id, r in self.responses.items() if user_id != viewer_id]
        for value in ("declined", "different_moment", "pending"):
            if value in values:
                return value
        return values[0] if values else "pending"


def _load_states(session: Session, room: Room) -> list[CandidateState]:
    """이번 회차 후보를 최근 날짜부터 불러와요."""
    candidates = list(
        session.scalars(
            select(Candidate)
            .where(Candidate.room_id == room.id, Candidate.round == room.round)
            .order_by(Candidate.event_date.desc(), Candidate.created_at, Candidate.id)
        )
    )
    if not candidates:
        return []
    ids = [c.id for c in candidates]
    responses: dict[str, dict[str, CandidateResponse]] = defaultdict(dict)
    for response in session.scalars(select(CandidateResponse).where(CandidateResponse.candidate_id.in_(ids))):
        responses[response.candidate_id][response.user_id] = response
    photos: dict[str, list[Photo]] = defaultdict(list)
    for candidate_id, photo in session.execute(
        select(CandidatePhoto.candidate_id, Photo)
        .join(Photo, Photo.id == CandidatePhoto.photo_id)
        .where(CandidatePhoto.candidate_id.in_(ids))
    ).all():
        photos[candidate_id].append(photo)
    for items in photos.values():
        items.sort(key=lambda p: (p.captured_at is None, as_utc(p.captured_at) if p.captured_at else None, p.id))
    return [CandidateState(c, responses[c.id], photos[c.id]) for c in candidates]


def refresh_room_status(room: Room, states: list[CandidateState]) -> None:
    """후보 결과에 맞춰 방 상태를 바꿔요. 후보가 없는 회차(분석 결과 후보 없음)는 그대로 둬요."""
    if room.status not in REVIEW_STATES or not states:
        return
    if not all(state.is_final() for state in states):
        room.status = "reviewing"
    elif any(state.status()[0] == "confirmed" for state in states):
        room.status = "recap_ready"
    else:
        room.status = "no_candidates"


# --- 응답 만들기 ---


def _photo_out(room_id: str, photo: Photo) -> CandidatePhotoOut:
    return CandidatePhotoOut(
        user_id=photo.user_id,
        photo_id=photo.id,
        captured_at=as_utc(photo.captured_at) if photo.captured_at else None,
        preview_url=f"/rooms/{room_id}/photos/{photo.id}/preview",
    )


def _match(candidate: Candidate) -> Match | None:
    # 분석이 종류를 구분하지 못하면 match는 null이에요(계약). 지금 가짜 분석은 종류를 모르니 null이에요.
    if candidate.match_kind is None:
        return None
    return Match(kind=candidate.match_kind, time_gap_minutes=candidate.time_gap_minutes)


def _candidate_out(room: Room, state: CandidateState, viewer_id: str) -> CandidateOut:
    candidate_status, reason = state.status()
    mine = state.responses.get(viewer_id)
    shared = state.all_approved
    return CandidateOut(
        candidate_id=state.candidate.id,
        candidate_status=candidate_status,
        event_date=state.candidate.event_date,
        match=_match(state.candidate),
        viewer_owned_photos=[_photo_out(room.id, p) for p in state.photos if p.user_id == viewer_id],
        photos=[_photo_out(room.id, p) for p in state.photos] if shared else [],
        viewer_visibility=mine.visibility if mine else "pending",
        partner_visibility=state.partner_value(viewer_id, "visibility"),
        viewer_confirmation=mine.confirmation if mine else "pending",
        partner_confirmation=state.partner_value(viewer_id, "confirmation"),
        exclusion_reason=reason,
    )


def _visible(states: list[CandidateState], viewer_id: str) -> list[CandidateState]:
    return [state for state in states if not state.hidden_from(viewer_id)]


def _candidate_list(room: Room, states: list[CandidateState], viewer_id: str) -> CandidateList:
    return CandidateList(
        room_id=room.id,
        round=room.round,
        items=[_candidate_out(room, state, viewer_id) for state in _visible(states, viewer_id)],
    )


# --- 푸시 알림 (KAN-48) ---


def _open_count(states: list[CandidateState], viewer_id: str) -> int:
    """viewer가 아직 답할 게 남은 후보 수: 공개 여부를 안 정했거나, 두 사람 모두 공개했는데 같은 순간 답을 안 한 후보."""
    count = 0
    for state in _visible(states, viewer_id):
        mine = state.responses.get(viewer_id)
        if mine is None:
            continue
        if mine.visibility == "pending" or (
            mine.confirmation == "pending" and state.status()[0] == "awaiting_confirmation"
        ):
            count += 1
    return count


def _notify_progress(
    session: Session, room: Room, user_id: str, status_before: str, open_before: int, open_after: int
) -> None:
    """답을 저장한 뒤 친구에게 알려요. 회고가 막 준비됐으면 recap_ready, 내 답이 막 다 끝났으면 friend_reviewed.

    같은 답을 다시 보내거나 이미 다 답한 뒤 바꾸는 경우에는 보내지 않아요(알림이 여러 번 가지 않게).
    """
    member_ids = session.scalars(select(RoomMember.user_id).where(RoomMember.room_id == room.id))
    others = [uid for uid in member_ids if uid != user_id]
    if room.status == "recap_ready" and status_before != "recap_ready":
        notify_after_commit(session, others, recap_ready(room.id))
        delete_photo_times(session, room.id)  # 사진 고르기가 끝나 찍은 시각 목록은 더 필요 없어요(KAN-143).
    elif open_before > 0 and open_after == 0:
        me = session.get(Profile, user_id)
        notify_after_commit(session, others, friend_reviewed(room.id, me.nickname if me else None))


# --- API ---


@router.get("/rooms/{room_id}/candidates", response_model=CandidateList)
def list_candidates(room_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> CandidateList:
    """이번 회차 후보 목록. 친구가 공개를 거절한 후보는 빠져요. 분석 전이면 빈 목록이에요."""
    room = _require_member_room(session, str(room_id), user.id)
    return _candidate_list(room, _load_states(session, room), user.id)


@router.put("/rooms/{room_id}/visibility", response_model=CandidateList)
def save_visibility(
    room_id: uuid.UUID, body: VisibilityRequest, user: CurrentUserDep, session: SessionDep
) -> CandidateList:
    """후보마다 내 사진 공개 여부를 한 번에 저장해요. 목록에 없는 후보는 그대로예요."""
    room = _require_member_room(session, str(room_id), user.id, lock=True)
    ensure_partner_present(session, room.id, user.id)
    if room.status not in REVIEW_STATES:
        raise _invalid_room_state()
    states = _load_states(session, room)
    by_id = {state.candidate.id: state for state in _visible(states, user.id)}
    status_before, open_before = room.status, _open_count(states, user.id)

    decisions: dict[str, bool] = {}
    for item in body.items:
        try:
            candidate_id = str(uuid.UUID(item.candidate_id))
        except ValueError:
            raise _candidate_not_found() from None
        if candidate_id not in by_id or user.id not in by_id[candidate_id].responses:
            raise _candidate_not_found()
        if decisions.get(candidate_id, item.approved) != item.approved:
            raise _error(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "validation_error", "같은 후보에 서로 다른 값이 들어 있어요."
            )
        decisions[candidate_id] = item.approved

    for candidate_id, approved in decisions.items():
        # 거뒀다가 다시 공개해도 같은 순간 답은 그대로 남아요. 두 사람 모두 same_moment였다면 바로 confirmed로 돌아가요.
        by_id[candidate_id].responses[user.id].visibility = "approved" if approved else "declined"
    # 심사 계정이면 가상 친구도 같은 후보를 공개해요(KAN-85).
    demo_reviewer.mirror_answers(
        session, room, user.id, [by_id[cid] for cid in decisions], "visibility", lambda _: "approved"
    )
    refresh_room_status(room, states)
    _notify_progress(session, room, user.id, status_before, open_before, _open_count(states, user.id))
    session.commit()
    return _candidate_list(room, states, user.id)


@router.put("/rooms/{room_id}/candidates/{candidate_id}/confirmation", response_model=CandidateOut)
def save_confirmation(
    room_id: uuid.UUID,
    candidate_id: uuid.UUID,
    body: ConfirmationRequest,
    user: CurrentUserDep,
    session: SessionDep,
) -> CandidateOut:
    """같은 순간이 맞는지 답해요. 친구가 답하기 전까지는 바꿀 수 있어요."""
    room = _require_member_room(session, str(room_id), user.id, lock=True)
    ensure_partner_present(session, room.id, user.id)
    if room.status not in REVIEW_STATES:
        raise _invalid_room_state()
    states = _load_states(session, room)
    state = next((s for s in _visible(states, user.id) if s.candidate.id == str(candidate_id)), None)
    if state is None or user.id not in state.responses:
        raise _candidate_not_found()
    mine = state.responses[user.id]

    if all(c != "pending" for c in state.confirmations):
        if mine.confirmation == body.decision:  # 네트워크 오류 뒤 같은 답을 다시 보낸 경우
            return _candidate_out(room, state, user.id)
        raise _error(status.HTTP_409_CONFLICT, "confirmation_closed", "두 사람의 답이 모두 정해져서 바꿀 수 없어요.")
    # 두 사람이 모두 공개해야 답할 수 있어요. 친구가 이미 different_moment로 답해 빠진 후보도 답할 수 없어요.
    # 내가 different_moment로 답해 빠진 후보는 친구가 답하기 전까지 내 답을 바꿀 수 있어요.
    if not state.all_approved or (mine.confirmation == "pending" and state.status()[0] != "awaiting_confirmation"):
        raise _error(
            status.HTTP_409_CONFLICT,
            "invalid_candidate_state",
            "지금은 이 후보에 답할 수 없어요. 목록을 다시 불러와 주세요.",
        )

    status_before, open_before = room.status, _open_count(states, user.id)
    mine.confirmation = body.decision
    demo_reviewer.mirror_answers(session, room, user.id, [state], "confirmation", lambda value: value)  # KAN-85
    refresh_room_status(room, states)
    _notify_progress(session, room, user.id, status_before, open_before, _open_count(states, user.id))
    session.commit()
    return _candidate_out(room, state, user.id)


@router.get("/rooms/{room_id}/recap", response_model=Recap)
def read_recap(room_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> Recap:
    """두 사람이 모두 같은 순간이라고 답한 후보(회고 카드)만 모아요."""
    room = _require_member_room(session, str(room_id), user.id)
    if room.status != "recap_ready":
        raise _error(status.HTTP_409_CONFLICT, "recap_not_ready", "아직 회고가 준비되지 않았어요.")
    items = [
        RecapItem(
            candidate_id=state.candidate.id,
            event_date=state.candidate.event_date,
            match=_match(state.candidate),
            photos=[_photo_out(room.id, p) for p in state.photos],
        )
        for state in _load_states(session, room)
        if state.status()[0] == "confirmed"
    ]
    return Recap(room_id=room.id, round=room.round, items=items)


@router.get(
    "/rooms/{room_id}/photos/{photo_id}/preview",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}, "image/png": {}, "image/webp": {}, "image/heic": {}}}},
)
def read_preview(
    room_id: uuid.UUID,
    photo_id: uuid.UUID,
    user: CurrentUserDep,
    session: SessionDep,
    storage: StorageDep,
    width: Annotated[int | None, Query(ge=64, le=1024, description="목록용. 긴 변을 이 크기로 줄여요")] = None,
) -> Response:
    """사진 미리보기(위치 정보를 지운 축소본). 내 사진이거나, 두 사람이 모두 공개한 이번 회차 후보의 사진만 볼 수 있어요."""
    room = _require_member_room(session, str(room_id), user.id)
    photo = session.get(Photo, str(photo_id))
    if photo is None or photo.room_id != room.id or not _can_see(session, room, photo, user.id):
        raise _error(status.HTTP_404_NOT_FOUND, "photo_not_found", "사진을 찾을 수 없어요.")
    try:
        data = storage.download(photo.storage_path)
    except StorageError as exc:
        raise _error(status.HTTP_503_SERVICE_UNAVAILABLE, "storage_unavailable", str(exc)) from exc
    if width is not None:
        # 홈 표지, 앨범, 회고 카드처럼 작은 칸에는 줄인 사진을 보내요(KAN-144).
        data = shrink_image(data, photo.content_type, width)
    # 공개를 거두면 바로 볼 수 없어야 해서 휴대폰이나 중간 서버에 저장해 두지 않게 해요.
    return Response(content=data, media_type=photo.content_type, headers={"Cache-Control": "private, no-store"})


def _can_see(session: Session, room: Room, photo: Photo, viewer_id: str) -> bool:
    if photo.user_id == viewer_id:
        return True
    return any(
        state.all_approved and any(p.id == photo.id for p in state.photos) for state in _load_states(session, room)
    )
