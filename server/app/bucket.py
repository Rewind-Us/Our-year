"""내년 버킷리스트와 친구에게 같이 하자고 제안하기 (KAN-53).

계약: docs/shots-api.md "버킷리스트 요청과 응답".

    내 버킷리스트        GET /bucket, POST /bucket/items, PATCH·DELETE /bucket/items/{item_id}
    친구별 요약          GET /bucket/friends
    제안 보내기와 답하기  POST /bucket/proposals, POST /bucket/proposals/{proposal_id}/response
    우리 버킷리스트      GET /bucket/shared/{friend_id}, PATCH /bucket/shared/{friend_id}/items/{shared_item_id}

친구는 잇기 방을 같이 쓰는 사람이에요(첫 베타). 방이 닫히면 더 이상 친구가 아니라서 그 사람과의 우리 버킷리스트도 볼 수 없어요.
"둘 다 저장한 것(both_saved)"은 두 사람의 버킷 항목 제목을 띄어쓰기, 문장부호, 대소문자를 빼고 비교해서 같으면 찾아요.
찾은 항목은 우리 버킷리스트를 열 때(친구별 요약, 우리 버킷리스트) 저장해서, "했어요" 표시를 남길 수 있게 해요.
"""

import re
import uuid
from collections import Counter
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.analysis import as_utc
from app.auth import CurrentUser, get_current_user
from app.db import get_session
from app.models import (
    BUCKET_MESSAGE_MAX_LENGTH,
    BUCKET_TITLE_MAX_LENGTH,
    BucketItem,
    BucketItemShot,
    BucketProposal,
    BucketProposalItem,
    BucketProposalStatus,
    Profile,
    RoomMember,
    SharedBucketItem,
    SharedBucketReason,
    Shot,
    utc_now,
)
from app.rooms import _error

router = APIRouter(prefix="/bucket", tags=["bucket"])

CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
SessionDep = Annotated[Session, Depends(get_session)]

# 한 사람이 가질 수 있는 버킷 항목 수와 한 번에 다루는 개수. 1년치 캡처(2,000장)보다 넉넉하게 잡았어요.
BUCKET_ITEM_LIMIT = 500
BATCH_LIMIT = 50
WAITING_STATUSES = ("pending", "later")

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=BUCKET_TITLE_MAX_LENGTH)]
Message = Annotated[str, StringConstraints(strip_whitespace=True, max_length=BUCKET_MESSAGE_MAX_LENGTH)]


# --- 요청과 응답 모양 ---


class BucketItemResponse(BaseModel):
    item_id: str
    title: str
    category_id: str | None
    shot_ids: list[str]
    saved_count: int
    first_saved_at: datetime | None
    done: bool
    created_at: datetime


class BucketList(BaseModel):
    items: list[BucketItemResponse]


class BucketItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title
    shot_ids: list[str] = Field(default_factory=list, max_length=BATCH_LIMIT)


class BucketItemPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title | None = None
    done: StrictBool | None = None


LastActivity = Literal["friend_responded", "friend_proposed", "i_proposed"]


class FriendSummary(BaseModel):
    friend_id: str
    nickname: str | None
    agreed_count: int
    waiting_count: int
    incoming_proposal_count: int
    both_saved_count: int
    last_activity: LastActivity | None


class FriendList(BaseModel):
    items: list[FriendSummary]


class ProposalCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    friend_id: str
    item_ids: list[str] = Field(min_length=1, max_length=BATCH_LIMIT)
    message: Message | None = None


class ProposalItem(BaseModel):
    item_id: str
    title: str


class ProposalResponse(BaseModel):
    proposal_id: str
    from_user_id: str
    to_user_id: str
    items: list[ProposalItem]
    message: str | None
    status: BucketProposalStatus
    created_at: datetime


class ProposalAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # 모르는 값은 계약대로 invalid_value로 알려 주려고 문자열로 받아요.
    response: Annotated[str, StringConstraints(max_length=20)]


class SharedItem(BaseModel):
    shared_item_id: str
    title: str
    reason: SharedBucketReason
    category_id: str | None
    done_by_me: bool
    done_by_friend: bool


class WaitingProposal(BaseModel):
    proposal_id: str
    direction: Literal["outgoing"] = "outgoing"
    titles: list[str]


class IncomingProposal(BaseModel):
    proposal_id: str
    titles: list[str]
    message: str | None


class SharedBucket(BaseModel):
    friend_id: str
    items: list[SharedItem]
    waiting: list[WaitingProposal]
    incoming: list[IncomingProposal]


class SharedItemPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    done: StrictBool


# --- 도우미 ---


def _uuid_or_none(value: str) -> str | None:
    try:
        return str(uuid.UUID(value))
    except (ValueError, AttributeError, TypeError):
        return None


def title_key(title: str) -> str:
    """제목 비교용 열쇠. "성수동 빵집 투어!"와 "성수동빵집투어"는 같은 항목으로 봐요."""
    return re.sub(r"[\W_]+", "", title.casefold())[:250]


def _pair(me: str, friend: str) -> tuple[str, str]:
    return (me, friend) if me < friend else (friend, me)


def friend_ids(session: Session, user_id: str) -> set[str]:
    """잇기 방을 같이 쓰는 사람들."""
    my_rooms = select(RoomMember.room_id).where(RoomMember.user_id == user_id)
    return set(
        session.scalars(
            select(RoomMember.user_id).where(RoomMember.room_id.in_(my_rooms), RoomMember.user_id != user_id).distinct()
        )
    )


def _require_friend(session: Session, user_id: str, friend_id: str) -> str:
    key = _uuid_or_none(friend_id)
    if key is None or key not in friend_ids(session, user_id):
        raise _error(status.HTTP_403_FORBIDDEN, "not_a_friend", "잇기 앨범을 같이 만든 친구에게만 제안할 수 있어요.")
    return key


def _item_not_found():
    return _error(status.HTTP_404_NOT_FOUND, "bucket_item_not_found", "버킷 항목을 찾을 수 없어요.")


def _owned_item(session: Session, user_id: str, item_id: str) -> BucketItem:
    key = _uuid_or_none(item_id)
    item = session.scalar(select(BucketItem).where(BucketItem.id == key, BucketItem.user_id == user_id)) if key else None
    if item is None:
        raise _item_not_found()
    return item


def _item_responses(session: Session, items: list[BucketItem]) -> list[BucketItemResponse]:
    """항목마다 붙은 캡처로 분류, 저장 횟수, 처음 저장한 때를 계산해요. 분류는 캡처의 현재 분류를 따라가요."""
    shots_by_item: dict[str, list[Shot]] = {item.id: [] for item in items}
    if items:
        rows = session.execute(
            select(BucketItemShot.item_id, Shot)
            .join(Shot, Shot.id == BucketItemShot.shot_id)
            .where(BucketItemShot.item_id.in_(list(shots_by_item)))
            .order_by(Shot.saved_at, Shot.id)
        )
        for item_id, shot in rows:
            shots_by_item[item_id].append(shot)
    responses = []
    for item in items:
        shots = shots_by_item[item.id]
        categories = Counter(shot.category_id for shot in shots if shot.category_id)
        # 가장 많이 나온 분류. 같으면 먼저 저장한 캡처의 분류예요(Counter는 처음 나온 순서를 지켜요).
        category = categories.most_common(1)[0][0] if categories else None
        responses.append(
            BucketItemResponse(
                item_id=item.id,
                title=item.title,
                category_id=category,
                shot_ids=[shot.id for shot in shots],
                saved_count=len(shots),
                first_saved_at=as_utc(shots[0].saved_at) if shots else None,
                done=item.done,
                created_at=as_utc(item.created_at),
            )
        )
    return responses


def _proposal_titles(session: Session, proposal_ids: list[str]) -> dict[str, list[tuple[str, str]]]:
    titles: dict[str, list[tuple[str, str]]] = {proposal_id: [] for proposal_id in proposal_ids}
    if proposal_ids:
        rows = session.execute(
            select(BucketProposalItem.proposal_id, BucketItem.id, BucketItem.title)
            .join(BucketItem, BucketItem.id == BucketProposalItem.item_id)
            .where(BucketProposalItem.proposal_id.in_(proposal_ids))
            .order_by(BucketItem.created_at, BucketItem.id)
        )
        for proposal_id, item_id, title in rows:
            titles[proposal_id].append((item_id, title))
    return titles


def _proposal_response(session: Session, proposal: BucketProposal) -> ProposalResponse:
    items = _proposal_titles(session, [proposal.id])[proposal.id]
    return ProposalResponse(
        proposal_id=proposal.id,
        from_user_id=proposal.from_user_id,
        to_user_id=proposal.to_user_id,
        items=[ProposalItem(item_id=item_id, title=title) for item_id, title in items],
        message=proposal.message,
        status=proposal.status,
        created_at=as_utc(proposal.created_at),
    )


def _item_category(session: Session, item: BucketItem) -> str | None:
    return _item_responses(session, [item])[0].category_id


def _add_shared(
    session: Session, me: str, friend: str, item: BucketItem, reason: SharedBucketReason
) -> None:
    """우리 버킷리스트에 넣어요. 같은 제목이 이미 있으면 그대로 둬요."""
    user_a, user_b = _pair(me, friend)
    source_key = f"title:{title_key(item.title)}"
    exists = session.scalar(
        select(SharedBucketItem.id).where(
            SharedBucketItem.user_a == user_a,
            SharedBucketItem.user_b == user_b,
            SharedBucketItem.source_key == source_key,
        )
    )
    if exists is not None:
        return
    row = SharedBucketItem(
        id=str(uuid.uuid4()),
        user_a=user_a,
        user_b=user_b,
        source_key=source_key,
        title=item.title,
        category_id=_item_category(session, item),
        reason=reason,
    )
    try:
        with session.begin_nested():
            session.add(row)
    except IntegrityError:
        pass  # 두 사람이 동시에 열어 같은 항목을 먼저 넣었어요.


def sync_both_saved(session: Session, me: str, friend: str) -> None:
    """두 사람의 버킷 항목 중 제목이 같은 것을 우리 버킷리스트에 넣어요."""
    mine = list(session.scalars(select(BucketItem).where(BucketItem.user_id == me).order_by(BucketItem.created_at)))
    theirs = {title_key(title) for title in session.scalars(select(BucketItem.title).where(BucketItem.user_id == friend))}
    theirs.discard("")
    for item in mine:
        if title_key(item.title) in theirs:
            _add_shared(session, me, friend, item, "both_saved")


def _shared_rows(session: Session, me: str, friend: str) -> list[SharedBucketItem]:
    user_a, user_b = _pair(me, friend)
    return list(
        session.scalars(
            select(SharedBucketItem)
            .where(SharedBucketItem.user_a == user_a, SharedBucketItem.user_b == user_b)
            .order_by(SharedBucketItem.created_at, SharedBucketItem.id)
        )
    )


def _waiting_proposals(session: Session, from_user: str, to_user: str) -> list[BucketProposal]:
    return list(
        session.scalars(
            select(BucketProposal)
            .where(
                BucketProposal.from_user_id == from_user,
                BucketProposal.to_user_id == to_user,
                BucketProposal.status.in_(WAITING_STATUSES),
            )
            .order_by(BucketProposal.created_at, BucketProposal.id)
        )
    )


def _last_activity(session: Session, me: str, friend: str) -> LastActivity | None:
    events: list[tuple[datetime, LastActivity]] = []
    for proposal in session.scalars(
        select(BucketProposal).where(
            or_(
                (BucketProposal.from_user_id == me) & (BucketProposal.to_user_id == friend),
                (BucketProposal.from_user_id == friend) & (BucketProposal.to_user_id == me),
            )
        )
    ):
        if proposal.from_user_id == me:
            events.append((as_utc(proposal.created_at), "i_proposed"))
            if proposal.responded_at is not None:
                events.append((as_utc(proposal.responded_at), "friend_responded"))
        else:
            events.append((as_utc(proposal.created_at), "friend_proposed"))
    return max(events, key=lambda event: event[0])[1] if events else None


def _drop_empty_proposals(session: Session) -> None:
    """항목을 지워 담긴 게 없어진 제안은 같이 지워요."""
    has_items = select(BucketProposalItem.proposal_id)
    session.execute(delete(BucketProposal).where(BucketProposal.id.not_in(has_items)))


def delete_user_bucket_rows(session: Session, user_id: str) -> None:
    """계정을 지울 때 버킷리스트를 지워요(app/closing.py). 테스트 SQLite는 외래 키를 확인하지 않아 직접 지워요."""
    item_ids = select(BucketItem.id).where(BucketItem.user_id == user_id)
    proposal_ids = select(BucketProposal.id).where(
        or_(BucketProposal.from_user_id == user_id, BucketProposal.to_user_id == user_id)
    )
    session.execute(delete(BucketProposalItem).where(BucketProposalItem.proposal_id.in_(proposal_ids)))
    session.execute(delete(BucketProposalItem).where(BucketProposalItem.item_id.in_(item_ids)))
    session.execute(
        delete(BucketProposal).where(or_(BucketProposal.from_user_id == user_id, BucketProposal.to_user_id == user_id))
    )
    session.execute(delete(BucketItemShot).where(BucketItemShot.item_id.in_(item_ids)))
    session.execute(delete(BucketItem).where(BucketItem.user_id == user_id))
    session.execute(
        delete(SharedBucketItem).where(or_(SharedBucketItem.user_a == user_id, SharedBucketItem.user_b == user_id))
    )


# --- 내 버킷리스트 ---


@router.get("", response_model=BucketList)
def list_bucket(user: CurrentUserDep, session: SessionDep) -> BucketList:
    items = list(
        session.scalars(
            select(BucketItem).where(BucketItem.user_id == user.id).order_by(BucketItem.created_at, BucketItem.id)
        )
    )
    return BucketList(items=_item_responses(session, items))


@router.post("/items", response_model=BucketItemResponse, status_code=201)
def create_item(body: BucketItemCreate, user: CurrentUserDep, session: SessionDep) -> BucketItemResponse:
    """버킷 항목을 만들어요. 캡처에서 만들면 그 캡처의 결정이 "내년에 해 볼래요(next_year)"가 돼요."""
    # 계정 삭제, 캡처 업로드와 같은 프로필 행을 잠가 한도 확인과 삭제가 엉키지 않게 해요.
    profile = session.get(Profile, user.id, with_for_update=True)
    if profile is None:
        raise _error(status.HTTP_403_FORBIDDEN, "consent_required", "약관에 먼저 동의해 주세요.")
    count = session.scalar(select(func.count()).select_from(BucketItem).where(BucketItem.user_id == user.id))
    if count >= BUCKET_ITEM_LIMIT:
        raise _error(422, "bucket_item_limit", f"버킷 항목은 {BUCKET_ITEM_LIMIT}개까지 만들 수 있어요.")

    shot_keys = list(dict.fromkeys(_uuid_or_none(shot_id) for shot_id in body.shot_ids))
    shots = list(session.scalars(select(Shot).where(Shot.id.in_([k for k in shot_keys if k]), Shot.user_id == user.id)))
    if None in shot_keys or len(shots) != len(shot_keys):
        raise _error(status.HTTP_404_NOT_FOUND, "shot_not_found", "캡처를 찾을 수 없어요.")
    if shots and session.scalar(select(BucketItemShot.shot_id).where(BucketItemShot.shot_id.in_(shot_keys)).limit(1)):
        raise _error(status.HTTP_409_CONFLICT, "shot_in_bucket", "이미 버킷리스트에 넣은 캡처예요.")

    item = BucketItem(id=str(uuid.uuid4()), user_id=user.id, title=body.title)
    session.add(item)
    session.flush()
    for shot in shots:
        session.add(BucketItemShot(item_id=item.id, shot_id=shot.id))
        shot.decision = "next_year"
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise _error(status.HTTP_409_CONFLICT, "shot_in_bucket", "이미 버킷리스트에 넣은 캡처예요.") from exc
    return _item_responses(session, [item])[0]


@router.patch("/items/{item_id}", response_model=BucketItemResponse)
def patch_item(item_id: str, body: BucketItemPatch, user: CurrentUserDep, session: SessionDep) -> BucketItemResponse:
    item = _owned_item(session, user.id, item_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("title", "") is None or changes.get("done", False) is None:
        raise _error(422, "validation_error", "입력 값을 다시 확인해 주세요.")
    for field, value in changes.items():
        setattr(item, field, value)
    session.commit()
    return _item_responses(session, [item])[0]


@router.delete("/items/{item_id}", status_code=204, response_class=Response)
def delete_item(item_id: str, user: CurrentUserDep, session: SessionDep) -> Response:
    """항목을 지워요. 붙은 캡처는 지우지 않고, 이미 우리 버킷리스트에 들어간 것도 남아요."""
    item = _owned_item(session, user.id, item_id)
    session.execute(delete(BucketProposalItem).where(BucketProposalItem.item_id == item.id))
    session.execute(delete(BucketItemShot).where(BucketItemShot.item_id == item.id))
    session.execute(delete(BucketItem).where(BucketItem.id == item.id))
    _drop_empty_proposals(session)
    session.commit()
    return Response(status_code=204)


# --- 친구 ---


@router.get("/friends", response_model=FriendList)
def list_friends(user: CurrentUserDep, session: SessionDep) -> FriendList:
    friends = friend_ids(session, user.id)
    nicknames = dict(session.execute(select(Profile.user_id, Profile.nickname).where(Profile.user_id.in_(friends))).all())
    summaries = []
    for friend in friends:
        sync_both_saved(session, user.id, friend)
        shared = _shared_rows(session, user.id, friend)
        waiting = _waiting_proposals(session, user.id, friend)
        waiting_items = (
            session.scalar(
                select(func.count(func.distinct(BucketProposalItem.item_id))).where(
                    BucketProposalItem.proposal_id.in_([proposal.id for proposal in waiting])
                )
            )
            if waiting
            else 0
        )
        summaries.append(
            FriendSummary(
                friend_id=friend,
                nickname=nicknames.get(friend),
                agreed_count=len(shared),
                waiting_count=waiting_items,
                incoming_proposal_count=len(_waiting_proposals(session, friend, user.id)),
                both_saved_count=sum(1 for row in shared if row.reason == "both_saved"),
                last_activity=_last_activity(session, user.id, friend),
            )
        )
    session.commit()
    summaries.sort(key=lambda summary: (summary.nickname or "", summary.friend_id))
    return FriendList(items=summaries)


# --- 제안 ---


@router.post("/proposals", response_model=ProposalResponse, status_code=201, responses={200: {"model": ProposalResponse}})
def create_proposal(
    body: ProposalCreate, response: Response, user: CurrentUserDep, session: SessionDep
) -> ProposalResponse:
    """내 항목을 친구에게 같이 하자고 보내요. 이미 기다리는 중이거나 우리 버킷리스트에 있는 항목은 다시 보내지 않아요."""
    friend = _require_friend(session, user.id, body.friend_id)
    keys = list(dict.fromkeys(_uuid_or_none(item_id) for item_id in body.item_ids))
    items = list(
        session.scalars(
            select(BucketItem)
            .where(BucketItem.id.in_([k for k in keys if k]), BucketItem.user_id == user.id)
            .order_by(BucketItem.created_at, BucketItem.id)
        )
    )
    if None in keys or len(items) != len(keys):
        raise _item_not_found()

    waiting = _waiting_proposals(session, user.id, friend)
    waiting_titles = _proposal_titles(session, [proposal.id for proposal in waiting])
    waiting_item_ids = {item_id for pairs in waiting_titles.values() for item_id, _ in pairs}
    shared_keys = {row.source_key for row in _shared_rows(session, user.id, friend)}
    new_items = [
        item
        for item in items
        if item.id not in waiting_item_ids and f"title:{title_key(item.title)}" not in shared_keys
    ]
    if not new_items:
        for proposal in reversed(waiting):
            if any(item_id in keys for item_id, _ in waiting_titles[proposal.id]):
                response.status_code = 200
                return _proposal_response(session, proposal)
        raise _error(status.HTTP_409_CONFLICT, "already_shared", "이미 우리 버킷리스트에 있는 항목이에요.")

    proposal = BucketProposal(
        id=str(uuid.uuid4()), from_user_id=user.id, to_user_id=friend, message=body.message or None
    )
    session.add(proposal)
    session.flush()
    for item in new_items:
        session.add(BucketProposalItem(proposal_id=proposal.id, item_id=item.id))
    session.commit()
    return _proposal_response(session, proposal)


@router.post("/proposals/{proposal_id}/response", response_model=ProposalResponse)
def answer_proposal(
    proposal_id: str, body: ProposalAnswer, user: CurrentUserDep, session: SessionDep
) -> ProposalResponse:
    """받은 제안에 답해요. accept면 담긴 항목이 두 사람의 우리 버킷리스트에 들어가요. later는 나중에 accept로 바꿀 수 있어요."""
    if body.response not in ("accept", "later"):
        raise _error(422, "invalid_value", "accept나 later로 답해 주세요.")
    key = _uuid_or_none(proposal_id)
    proposal = session.get(BucketProposal, key, with_for_update=True) if key else None
    if proposal is None or user.id not in (proposal.from_user_id, proposal.to_user_id):
        raise _error(status.HTTP_404_NOT_FOUND, "bucket_proposal_not_found", "제안을 찾을 수 없어요.")
    if proposal.to_user_id != user.id:
        raise _error(status.HTTP_403_FORBIDDEN, "not_proposal_recipient", "받은 사람만 답할 수 있어요.")
    friend = _require_friend(session, user.id, proposal.from_user_id)

    if proposal.status == "accepted":
        if body.response == "later":
            raise _error(status.HTTP_409_CONFLICT, "invalid_proposal_state", "이미 같이 하기로 한 제안이에요.")
        return _proposal_response(session, proposal)

    proposal.responded_at = utc_now()
    if body.response == "later":
        proposal.status = "later"
    else:
        proposal.status = "accepted"
        item_ids = select(BucketProposalItem.item_id).where(BucketProposalItem.proposal_id == proposal.id)
        for item in session.scalars(select(BucketItem).where(BucketItem.id.in_(item_ids)).order_by(BucketItem.created_at)):
            _add_shared(session, user.id, friend, item, "proposed")
    session.commit()
    return _proposal_response(session, proposal)


# --- 우리 버킷리스트 ---


def _shared_item(row: SharedBucketItem, me: str) -> SharedItem:
    mine_is_a = row.user_a == me
    return SharedItem(
        shared_item_id=row.id,
        title=row.title,
        reason=row.reason,
        category_id=row.category_id,
        done_by_me=row.done_by_a if mine_is_a else row.done_by_b,
        done_by_friend=row.done_by_b if mine_is_a else row.done_by_a,
    )


@router.get("/shared/{friend_id}", response_model=SharedBucket)
def get_shared(friend_id: str, user: CurrentUserDep, session: SessionDep) -> SharedBucket:
    friend = _require_friend(session, user.id, friend_id)
    sync_both_saved(session, user.id, friend)
    session.commit()
    outgoing = _waiting_proposals(session, user.id, friend)
    incoming = _waiting_proposals(session, friend, user.id)
    titles = _proposal_titles(session, [proposal.id for proposal in outgoing + incoming])
    return SharedBucket(
        friend_id=friend,
        items=[_shared_item(row, user.id) for row in _shared_rows(session, user.id, friend)],
        waiting=[
            WaitingProposal(proposal_id=p.id, titles=[title for _, title in titles[p.id]]) for p in outgoing
        ],
        incoming=[
            IncomingProposal(proposal_id=p.id, titles=[title for _, title in titles[p.id]], message=p.message)
            for p in incoming
        ],
    )


@router.patch("/shared/{friend_id}/items/{shared_item_id}", response_model=SharedItem)
def patch_shared(
    friend_id: str, shared_item_id: str, body: SharedItemPatch, user: CurrentUserDep, session: SessionDep
) -> SharedItem:
    """"했어요" 표시는 내 쪽만 바꿔요."""
    friend = _require_friend(session, user.id, friend_id)
    user_a, user_b = _pair(user.id, friend)
    key = _uuid_or_none(shared_item_id)
    row = (
        session.scalar(
            select(SharedBucketItem).where(
                SharedBucketItem.id == key, SharedBucketItem.user_a == user_a, SharedBucketItem.user_b == user_b
            )
        )
        if key
        else None
    )
    if row is None:
        raise _error(status.HTTP_404_NOT_FOUND, "shared_bucket_item_not_found", "우리 버킷 항목을 찾을 수 없어요.")
    if row.user_a == user.id:
        row.done_by_a = body.done
    else:
        row.done_by_b = body.done
    session.commit()
    return _shared_item(row, user.id)
