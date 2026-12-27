"""잇기 사진을 고르기 전에 두 사람이 찍은 시각을 맞춰 보는 API (KAN-143).

두 사람 사진은 찍은 시각이 겹칠 때만 비교돼요. 그래서 한 해 사진의 찍은 시각만 먼저 모아,
친구도 사진을 찍고 있던 때를 알려 줘요. 앱은 그 시각의 사진을 골라 두고, 사진은 사용자가 제출해야 올라가요.

    민지: PUT /rooms/{id}/photo-times {"minutes": [...], "consent": true}  → waiting. 우경에게 photo_times_waiting 푸시
    우경: PUT /rooms/{id}/photo-times {"minutes": [...], "consent": true}  → ready, 우경의 겹친 시각. 민지에게 photo_times_ready 푸시
    민지: GET /rooms/{id}/photo-times                                       → ready, 민지의 겹친 시각

- 시각은 1970년부터 센 분(epoch 분)이에요. 사진 ID, 위치, 파일 이름은 받지 않아요.
- 응답에는 내 시각만 있어요. 친구의 시각, 장수, 시각 차이는 넣지 않아요.
- 친구가 이미 사진을 냈으면 목록 대신 낸 사진의 촬영 시각과 맞춰요. 분석이 그 사진들하고만 비교해서예요.
  시각을 보내지 않는 옛 앱(1.1.0까지)이나 직접 고른 친구와도 이렇게 맞춰져요.
- 겹치는지 알려 주는 것만으로 친구의 하루를 캐낼 수 있어서, 돌려주는 수(RESULT_LIMIT)와
  목록을 바꿀 수 있는 횟수(MAX_CHANGES)를 정해 뒀어요. 횟수를 다 쓰면 마지막에 받은 목록으로 답해요.
- 앨범 나가기, 올린 사진 모두 삭제, 계정 삭제에서 지우고, 회고 카드가 나오면 두 사람 것을 모두 지워요.
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import demo_reviewer
from app.analysis import as_utc
from app.auth import CurrentUser, get_current_user
from app.config import Settings, get_settings
from app.db import get_session
from app.models import Photo, PhotoTimes, Profile, Room, RoomMember, Submission, SubmissionPhoto, utc_now
from app.photos import _already_submitted, _invalid_room_state, _require_member_room
from app.push import notify_after_commit, photo_times_ready, photo_times_waiting
from app.rooms import _error, ensure_partner_present
from app.time_match import match_minutes

router = APIRouter(tags=["photos"])

CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]

KST = timezone(timedelta(hours=9))
MAX_MINUTES = 20_000
MAX_CHANGES = 10
RESULT_LIMIT = 120  # 제출 한도(60장)의 두 배. 뺀 사진 자리를 채울 여분이에요.


class PhotoTimesRequest(BaseModel):
    minutes: list[int] = Field(max_length=MAX_MINUTES, description="사진을 찍은 시각(epoch 분). 순서는 상관없어요")
    consent: bool | None = Field(default=None, description="찍은 시각을 서버로 보내는 데 동의했는지. true여야 저장해요")


class PhotoTimesResponse(BaseModel):
    status: Literal["not_sent", "waiting", "ready"] = Field(
        description="not_sent(내가 아직 안 보냄), waiting(친구를 기다림), ready(맞춰 봤음)"
    )
    minutes: list[int] = Field(description="친구도 사진을 찍던 때의 내 시각. 먼저 낼 순서예요. ready가 아니면 비어 있어요")


def delete_photo_times(session: Session, room_id: str, user_id: str | None = None) -> None:
    """시각 목록을 지워요. user_id가 없으면 방의 모든 목록이에요. 커밋은 부른 쪽에서 해요."""
    query = delete(PhotoTimes).where(PhotoTimes.room_id == room_id)
    if user_id is not None:
        query = query.where(PhotoTimes.user_id == user_id)
    session.execute(query)


def _other_member(session: Session, room_id: str, user_id: str) -> str | None:
    return session.scalar(
        select(RoomMember.user_id)
        .where(RoomMember.room_id == room_id, RoomMember.user_id != user_id)
        .order_by(RoomMember.seat)
    )


def _friend_minutes(session: Session, room: Room, user_id: str, friend_id: str, mine: list[int]) -> list[int] | None:
    """맞춰 볼 친구 시각. 친구가 낸 것도 보낸 것도 없으면 None."""
    if session.get(Submission, (room.id, friend_id)) is not None:
        times = session.scalars(
            select(Photo.captured_at)
            .join(SubmissionPhoto, SubmissionPhoto.photo_id == Photo.id)
            .where(
                SubmissionPhoto.room_id == room.id,
                SubmissionPhoto.user_id == friend_id,
                Photo.captured_at.is_not(None),
            )
        )
        return [int(as_utc(at).timestamp() // 60) for at in times]
    if demo_reviewer.friend_in_room(session, room, user_id) == friend_id:
        return mine  # 심사용 가상 친구는 심사 계정 사진을 따라 내니까 모든 때가 겹쳐요(KAN-85).
    sent = session.get(PhotoTimes, (room.id, friend_id))
    return None if sent is None else sent.minutes


def _result(session: Session, room: Room, user_id: str) -> PhotoTimesResponse:
    mine = session.get(PhotoTimes, (room.id, user_id))
    if mine is None:
        return PhotoTimesResponse(status="not_sent", minutes=[])
    friend_id = _other_member(session, room.id, user_id)
    theirs = None if friend_id is None else _friend_minutes(session, room, user_id, friend_id, mine.minutes)
    if theirs is None:
        return PhotoTimesResponse(status="waiting", minutes=[])
    return PhotoTimesResponse(status="ready", minutes=match_minutes(mine.minutes, theirs)[:RESULT_LIMIT])


@router.put("/rooms/{room_id}/photo-times", response_model=PhotoTimesResponse)
def put_photo_times(
    room_id: uuid.UUID, body: PhotoTimesRequest, user: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> PhotoTimesResponse:
    """내 사진의 찍은 시각을 보내고 친구와 겹친 때를 받아요. 같은 목록을 다시 보내도 괜찮아요."""
    room = _require_member_room(session, str(room_id), user.id, lock=True)
    ensure_partner_present(session, room.id, user.id)
    if body.consent is not True:
        raise _error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "photo_times_consent_required",
            "찍은 시각을 보내는 데 동의해야 맞춰 볼 수 있어요.",
        )
    if session.get(Submission, (room.id, user.id)) is not None:
        raise _already_submitted()
    if room.status != "awaiting_submission":
        raise _invalid_room_state()

    # 분석과 같은 기간(한국 시각 TARGET_YEAR)만 남겨요.
    start = int(datetime(settings.target_year, 1, 1, tzinfo=KST).timestamp() // 60)
    end = int(datetime(settings.target_year + 1, 1, 1, tzinfo=KST).timestamp() // 60)
    minutes = sorted({minute for minute in body.minutes if start <= minute < end})

    saved = session.get(PhotoTimes, (room.id, user.id))
    if saved is None:
        session.add(PhotoTimes(room_id=room.id, user_id=user.id, minutes=minutes))
        session.flush()
        _notify_friend(session, room, user.id)
    elif saved.minutes != minutes and saved.changes < MAX_CHANGES:
        saved.minutes = minutes
        saved.changes += 1
        saved.updated_at = utc_now()
    result = _result(session, room, user.id)
    session.commit()
    return result


def _notify_friend(session: Session, room: Room, user_id: str) -> None:
    """처음 보냈을 때 한 번만 알려요. 친구가 이미 사진을 냈으면 할 일이 없어서 알리지 않아요."""
    friend_id = _other_member(session, room.id, user_id)
    if friend_id is None or session.get(Submission, (room.id, friend_id)) is not None:
        return
    me = session.get(Profile, user_id)
    nickname = me.nickname if me else None
    friend_waiting = session.get(PhotoTimes, (room.id, friend_id)) is not None
    message = photo_times_ready(room.id) if friend_waiting else photo_times_waiting(room.id, nickname)
    notify_after_commit(session, [friend_id], message)


@router.get("/rooms/{room_id}/photo-times", response_model=PhotoTimesResponse)
def read_photo_times(room_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> PhotoTimesResponse:
    """친구를 기다리는 동안 다시 물어볼 때 써요. 시각 목록을 다시 보내지 않아도 돼요."""
    room = _require_member_room(session, str(room_id), user.id)
    ensure_partner_present(session, room.id, user.id)
    return _result(session, room, user.id)
