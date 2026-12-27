"""푸시 알림 (KAN-48).

앱(Expo)이 expo-notifications로 받은 푸시 토큰("ExponentPushToken[...]")을 서버에 등록하고,
서버는 방에서 일이 생기면 Expo 푸시 서비스(https://exp.host)로 알림을 보내요. Expo가 애플(APNs)에 전달해요.
애플 푸시 키(.p8)는 서버가 아니라 Expo(EAS) 계정에 한 번 올려요(eas credentials).

    앱:   POST   /me/push-tokens  {"token": "ExponentPushToken[...]", "platform": "ios"}   알림 켜기, 로그인할 때마다
    앱:   DELETE /me/push-tokens  {"token": "ExponentPushToken[...]"}                      로그아웃, 알림 끄기

보내는 알림(data.type)

    friend_submitted   친구가 사진을 골라 냈어요          → 방의 다른 사람
    analysis_finished  분석이 끝났어요(후보 있음/없음/실패, 시간 초과 실패 포함) → 방의 모든 사람
    friend_reviewed    친구가 공개 여부와 같은 순간 확인을 마쳤어요 → 방의 다른 사람
    recap_ready        회고 카드가 준비됐어요              → 방의 다른 사람(마지막으로 답한 사람은 화면을 보고 있어요)

    photo_times_waiting  친구가 사진을 같이 고르려고 기다려요 → 방의 다른 사람(app/photo_times.py, KAN-143)
    photo_times_ready    두 사람 시각을 맞춰 봤어요          → 먼저 와서 기다리던 사람

    friend_left        친구가 앨범을 나갔어요(계정 삭제 포함) → 남은 사람(12/10 대흠 결정. 12/5에는 안 보내기로 했었어요)
    share_requested    친구가 회고 공유 링크를 만들었어요(동의 필요) → 방의 다른 사람(app/share.py)
    share_ready        모두 동의해서 공유 링크가 열렸어요      → 방의 다른 사람

보내는 때: DB에 바뀐 내용이 저장(commit)된 뒤에만 보내요. 저장이 실패하면 알림도 안 가요.
notify_after_commit()을 부르면 받을 사람의 토큰을 그 자리에서 읽어 두고, 커밋이 끝나면 보내요.
API 서버와 분석 워커(KAN-43) 어디서 불러도 똑같이 동작해요.

보내기는 별도 스레드에서 해서 API 응답이 늦어지지 않아요. 알림이 실패해도 API는 성공으로 끝나요(로그만 남겨요).
Expo가 "이 토큰은 앱이 지워졌어요(DeviceNotRegistered)"라고 답하면 그 토큰을 지워요.

알림 문구에 사진, 위치, 후보 내용은 넣지 않아요. 친구 닉네임과 방 ID만 들어가요.
"""

import logging
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Annotated, Literal, Protocol

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import Engine, delete, event, select
from sqlalchemy.orm import Session

from app.auth import CurrentUser, get_current_user
from app.config import get_settings
from app.db import get_session
from app.models import PUSH_TOKEN_MAX_LENGTH, Profile, PushToken, utc_now

logger = logging.getLogger(__name__)

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"
EXPO_BATCH_SIZE = 100  # Expo는 요청 한 번에 메시지 100개까지 받아요.
_PENDING_KEY = "kan48_pending_push"

PushType = Literal[
    "friend_submitted", "analysis_finished", "friend_reviewed", "recap_ready", "friend_left", "share_requested", "share_ready",
    "photo_times_waiting", "photo_times_ready",
]


@dataclass(frozen=True)
class PushMessage:
    type: PushType
    title: str
    body: str
    room_id: str


@dataclass
class OutgoingPush:
    """보낼 알림 한 묶음: 같은 메시지를 받을 토큰들."""

    message: PushMessage
    tokens: list[str]
    engine: Engine | None = field(default=None, repr=False)  # 죽은 토큰을 지울 때 쓸 DB


# --- 보내는 쪽 ---


class PushSender(Protocol):
    def send(self, pushes: list[OutgoingPush]) -> None: ...


class ExpoPushSender:
    """Expo 푸시 서비스로 보내요. 별도 스레드에서 돌아서 API 응답을 붙잡지 않아요."""

    def __init__(self, access_token: str | None = None, timeout: float = 10.0):
        self.headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if access_token:
            self.headers["Authorization"] = f"Bearer {access_token}"
        self.timeout = timeout
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="push")

    def send(self, pushes: list[OutgoingPush]) -> None:
        self._pool.submit(self._send_now, pushes)

    def _send_now(self, pushes: list[OutgoingPush]) -> None:
        try:
            messages = [(push, token) for push in pushes for token in push.tokens]
            for start in range(0, len(messages), EXPO_BATCH_SIZE):
                self._send_batch(messages[start : start + EXPO_BATCH_SIZE])
        except Exception:  # 알림 실패가 서버를 멈추면 안 돼요.
            logger.exception("푸시 알림을 보내지 못했어요")

    def _send_batch(self, batch: list[tuple[OutgoingPush, str]]) -> None:
        payload = [
            {
                "to": token,
                "title": push.message.title,
                "body": push.message.body,
                "data": {"type": push.message.type, "room_id": push.message.room_id},
                "sound": "default",
            }
            for push, token in batch
        ]
        response = httpx.post(EXPO_PUSH_URL, json=payload, headers=self.headers, timeout=self.timeout)
        if response.status_code >= 300:
            logger.warning("Expo 푸시 응답 %s", response.status_code)
            return
        tickets = response.json().get("data", [])
        dead = [
            (push, token)
            for (push, token), ticket in zip(batch, tickets, strict=False)
            if ticket.get("status") == "error" and (ticket.get("details") or {}).get("error") == "DeviceNotRegistered"
        ]
        for push, token in dead:
            forget_token(push.engine, token)


class LogPushSender:
    """PUSH_PROVIDER=off일 때. 보내지 않고 로그만 남겨요."""

    def send(self, pushes: list[OutgoingPush]) -> None:
        for push in pushes:
            logger.info("푸시(보내지 않음) %s → 휴대폰 %d대", push.message.type, len(push.tokens))


class MemoryPushSender:
    """테스트용. 보낸 알림을 목록에 모아요."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, PushMessage]] = []

    def send(self, pushes: list[OutgoingPush]) -> None:
        self.sent.extend((token, push.message) for push in pushes for token in push.tokens)

    def types_for(self, token: str) -> list[str]:
        return [message.type for to, message in self.sent if to == token]


def forget_token(engine: Engine | None, token: str) -> None:
    if engine is None:
        return
    with Session(bind=engine) as session:
        session.execute(delete(PushToken).where(PushToken.token == token))
        session.commit()
    logger.info("앱이 지워진 휴대폰의 푸시 토큰을 지웠어요")


_sender_override: PushSender | None = None
_default_sender: PushSender | None = None


def set_push_sender(sender: PushSender | None) -> None:
    """테스트가 MemoryPushSender를 끼울 때 써요. None이면 설정값(PUSH_PROVIDER)으로 돌아가요."""
    global _sender_override
    _sender_override = sender


def get_push_sender() -> PushSender:
    global _default_sender
    if _sender_override is not None:
        return _sender_override
    if _default_sender is None:
        settings = get_settings()
        if settings.push_provider == "expo":
            token = settings.expo_access_token.get_secret_value() if settings.expo_access_token else None
            _default_sender = ExpoPushSender(token)
        else:
            _default_sender = LogPushSender()
    return _default_sender


# --- 커밋 뒤에 보내기 ---


def notify_after_commit(session: Session, user_ids: Iterable[str], message: PushMessage) -> None:
    """user_ids의 휴대폰들에 message를 보내도록 예약해요. 이 세션이 커밋에 성공하면 보내요."""
    ids = sorted(set(user_ids))
    if not ids:
        return
    tokens = list(session.scalars(select(PushToken.token).where(PushToken.user_id.in_(ids)).order_by(PushToken.token)))
    if not tokens:
        return
    pending: list[OutgoingPush] = session.info.setdefault(_PENDING_KEY, [])
    pending.append(OutgoingPush(message=message, tokens=tokens, engine=session.get_bind()))


@event.listens_for(Session, "after_commit")
def _send_pending(session: Session) -> None:
    pending = session.info.pop(_PENDING_KEY, None)
    if not pending:
        return
    try:
        get_push_sender().send(pending)
    except Exception:
        logger.exception("푸시 알림을 보내지 못했어요")


@event.listens_for(Session, "after_rollback")
def _drop_pending(session: Session) -> None:
    session.info.pop(_PENDING_KEY, None)


# --- 알림 문구 ---


def friend_submitted(room_id: str, nickname: str | None, analysis_started: bool) -> PushMessage:
    who = f"{nickname}님" if nickname else "친구"
    body = "두 사람 사진이 모두 모여 분석을 시작했어요." if analysis_started else "내 사진도 골라 주세요."
    return PushMessage("friend_submitted", f"{who}이 사진을 골랐어요", body, room_id)


def analysis_finished(room_id: str, room_status: str) -> PushMessage:
    if room_status == "reviewing":
        return PushMessage("analysis_finished", "같이 보낸 순간을 찾았어요", "어떤 순간인지 확인해 보세요.", room_id)
    if room_status == "no_candidates":
        return PushMessage(
            "analysis_finished", "이번엔 같은 순간을 찾지 못했어요", "다른 사진으로 다시 골라 볼 수 있어요.", room_id
        )
    return PushMessage("analysis_finished", "분석이 잘 끝나지 않았어요", "앱에서 다시 시도해 주세요.", room_id)


def friend_reviewed(room_id: str, nickname: str | None) -> PushMessage:
    who = f"{nickname}님" if nickname else "친구"
    return PushMessage("friend_reviewed", f"{who}이 확인을 마쳤어요", "남은 순간을 확인해 주세요.", room_id)


def recap_ready(room_id: str) -> PushMessage:
    return PushMessage("recap_ready", "회고 카드가 준비됐어요", "같이 보낸 순간을 모아 봤어요.", room_id)


def friend_joined(room_id: str, nickname: str | None) -> PushMessage:
    """친구가 초대 코드로 방에 들어왔어요(KAN-129). 방 대기 화면을 나가 있어도 알 수 있게 해요."""
    who = f"{nickname}님이" if nickname else "친구가"
    return PushMessage("friend_joined", f"{who} 들어왔어요", "이제 같이 보낸 날 사진을 골라 보세요.", room_id)


def photo_times_waiting(room_id: str, nickname: str | None) -> PushMessage:
    """친구가 먼저 사진 고르기를 열고 기다려요(KAN-143)."""
    who = f"{nickname}님이" if nickname else "친구가"
    return PushMessage(
        "photo_times_waiting", f"{who} 사진을 같이 고르려고 기다려요", "앨범에서 「사진 고르기」를 열어 주세요.", room_id
    )


def photo_times_ready(room_id: str) -> PushMessage:
    return PushMessage("photo_times_ready", "친구와 찍은 시각을 맞춰 봤어요", "이제 사진을 확인하고 제출해 주세요.", room_id)


def friend_left(room_id: str, nickname: str | None) -> PushMessage:
    """친구가 앨범을 나갔거나 계정을 지웠어요(12/10 대흠 결정). 앨범과 내 사진은 그대로 남아요."""
    who = f"{nickname}님이" if nickname else "친구가"
    body = f"{who} 앨범을 나갔어요. 앨범은 그대로 볼 수 있어요."
    return PushMessage("friend_left", "친구가 앨범을 나갔어요", body, room_id)



# --- 토큰 등록 API ---

router = APIRouter(prefix="/me/push-tokens", tags=["push"])

CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
SessionDep = Annotated[Session, Depends(get_session)]


class PushTokenRequest(BaseModel):
    token: str = Field(min_length=1, max_length=PUSH_TOKEN_MAX_LENGTH, description='예: "ExponentPushToken[xxxx]"')
    platform: Literal["ios", "android"] = "ios"


class PushTokenDelete(BaseModel):
    token: str = Field(min_length=1, max_length=PUSH_TOKEN_MAX_LENGTH)


class PushTokenState(BaseModel):
    token: str
    platform: str
    registered: bool


def _invalid_token() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail={"code": "invalid_push_token", "message": "푸시 토큰 모양이 달라요. ExponentPushToken[...]을 보내 주세요."},
    )


def _looks_like_expo_token(token: str) -> bool:
    return (token.startswith("ExponentPushToken[") or token.startswith("ExpoPushToken[")) and token.endswith("]")


@router.post("", response_model=PushTokenState)
def register_push_token(body: PushTokenRequest, user: CurrentUserDep, session: SessionDep) -> PushTokenState:
    """이 휴대폰의 푸시 토큰을 내 계정에 등록해요. 같은 토큰을 다시 보내도 괜찮아요(로그인할 때마다 불러도 돼요).

    같은 휴대폰에서 다른 계정으로 로그인했다면 토큰의 주인을 지금 계정으로 옮겨요(앞 계정에는 더 안 가요).
    """
    token = body.token.strip()
    if not _looks_like_expo_token(token):
        raise _invalid_token()
    if session.get(Profile, user.id) is None:
        session.add(Profile(user_id=user.id))
        session.flush()
    row = session.get(PushToken, token)
    if row is None:
        session.add(PushToken(token=token, user_id=user.id, platform=body.platform))
    else:
        row.user_id = user.id
        row.platform = body.platform
        row.updated_at = utc_now()
    session.commit()
    return PushTokenState(token=token, platform=body.platform, registered=True)


@router.delete("", response_model=PushTokenState)
def delete_push_token(body: PushTokenDelete, user: CurrentUserDep, session: SessionDep) -> PushTokenState:
    """이 휴대폰에 알림을 그만 보내요(로그아웃, 알림 끄기). 없는 토큰이어도 오류 없이 끝나요."""
    token = body.token.strip()
    row = session.get(PushToken, token)
    platform = row.platform if row is not None else "ios"
    if row is not None and row.user_id == user.id:  # 다른 사람 토큰은 지우지 않아요.
        session.delete(row)
        session.commit()
    return PushTokenState(token=token, platform=platform, registered=False)
