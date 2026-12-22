"""회고 공유 링크 (KAN-78).

앱이 없는 친구에게도 회고 카드를 링크로 보여 줘요. 방의 모든 사람이 동의해야 링크가 열려요.

    앱:  GET    /rooms/{id}/share-links                   이 방의 지금 링크({"link": null}이면 없음)
    앱:  POST   /rooms/{id}/share-links                   링크 만들기. 이미 있으면 그 링크에 내 동의를 더해 돌려줘요
    앱:  PUT    /rooms/{id}/share-links/{link_id}/consent  친구가 만든 링크에 동의
    앱:  DELETE /rooms/{id}/share-links/{link_id}         누구든 링크 끄기(되돌릴 수 없어요. 다시 만들면 새 주소)
    웹:  GET    /s/{token}                                로그인 없이 보는 회고 페이지
    웹:  GET    /s/{token}/photos/{photo_id}              그 페이지의 사진

링크 상태(link_status, 저장하지 않고 계산해요)
    revoked          누군가 껐어요
    expired          만든 뒤 SHARE_LINK_DAYS(기본 30일)가 지났어요
    active           지금 방에 있는 모든 사람이 동의했어요
    pending_consent  아직 동의하지 않은 사람이 있어요

지켜야 할 것
- 웹페이지와 사진은 active일 때만 보여요. 그 밖에는 모두 같은 404 "볼 수 없는 링크"예요(있는지조차 알 수 없게).
- 사진은 두 사람이 모두 「맞아요」한 회고 카드의 사진만 보여요. 공개를 거두면 바로 빠져요(페이지를 매번 새로 만들어요).
- 사진 응답은 저장하지 않게(no-store) 보내요. 링크를 끄면 바로 볼 수 없어요.
- 방을 나가거나 계정을 지우면 그 방의 링크를 지워요(app/closing.py의 _delete_share_links).
- 토큰은 로그에 남기지 않아요(uvicorn 접근 로그에서 가려요). 없는 토큰을 많이 부르는 IP는 잠깐 막아요(429).
"""

import logging
import secrets
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta
from html import escape
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import demo_reviewer
from app.analysis import as_utc
from app.auth import CurrentUser, get_current_user
from app.candidates import _load_states
from app.config import get_settings
from app.db import get_session
from app.models import Photo, Profile, Room, RoomMember, ShareLink, ShareLinkConsent, utc_now
from app.photos import _require_member_room
from app.push import PushMessage, notify_after_commit
from app.rooms import _error, ensure_partner_present
from app.storage import PhotoStorage, StorageError, get_photo_storage
from app.web import page

router = APIRouter(tags=["share"])

CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
SessionDep = Annotated[Session, Depends(get_session)]
StorageDep = Annotated[PhotoStorage, Depends(get_photo_storage)]

LinkStatus = Literal["pending_consent", "active", "revoked", "expired"]


class ShareLinkOut(BaseModel):
    link_id: str
    url: str
    link_status: LinkStatus
    expires_at: datetime
    created_by_me: bool
    viewer_consented: bool
    partner_consented: bool


class ShareLinkState(BaseModel):
    link: ShareLinkOut | None


# --- 상태 계산 ---


def _member_ids(session: Session, room_id: str) -> set[str]:
    return set(session.scalars(select(RoomMember.user_id).where(RoomMember.room_id == room_id)))


def _consent_ids(session: Session, link_id: str) -> set[str]:
    return set(session.scalars(select(ShareLinkConsent.user_id).where(ShareLinkConsent.link_id == link_id)))


def link_status(session: Session, link: ShareLink, now: datetime | None = None) -> LinkStatus:
    if link.revoked_at is not None:
        return "revoked"
    if (now or utc_now()) >= as_utc(link.expires_at):
        return "expired"
    if _member_ids(session, link.room_id) <= _consent_ids(session, link.id):
        return "active"
    return "pending_consent"


def _live_link(session: Session, room_id: str) -> ShareLink | None:
    """아직 끄지 않았고 만료되지 않은 링크(방마다 하나)."""
    now = utc_now()
    for link in session.scalars(
        select(ShareLink).where(ShareLink.room_id == room_id, ShareLink.revoked_at.is_(None)).order_by(ShareLink.created_at.desc())
    ):
        if as_utc(link.expires_at) > now:
            return link
    return None


def _base_url(request: Request) -> str:
    configured = get_settings().public_base_url
    return (configured or str(request.base_url)).rstrip("/")


def _link_out(session: Session, request: Request, link: ShareLink, viewer_id: str) -> ShareLinkOut:
    consents = _consent_ids(session, link.id)
    others = _member_ids(session, link.room_id) - {viewer_id}
    return ShareLinkOut(
        link_id=link.id,
        url=f"{_base_url(request)}/s/{link.token}",
        link_status=link_status(session, link),
        expires_at=as_utc(link.expires_at),
        created_by_me=link.created_by == viewer_id,
        viewer_consented=viewer_id in consents,
        partner_consented=bool(others) and others <= consents,
    )


def _consent(session: Session, link: ShareLink, user_id: str) -> None:
    if session.get(ShareLinkConsent, (link.id, user_id)) is None:
        session.add(ShareLinkConsent(link_id=link.id, user_id=user_id))
        session.flush()


def _nickname(session: Session, user_id: str) -> str | None:
    profile = session.get(Profile, user_id)
    return profile.nickname if profile else None


def share_requested(room_id: str, nickname: str | None) -> PushMessage:
    who = f"{nickname}님이" if nickname else "친구가"
    return PushMessage("share_requested", "회고를 링크로 공유할까요?", f"{who} 회고 공유 링크를 만들었어요. 동의하면 링크가 열려요.", room_id)


def share_ready(room_id: str) -> PushMessage:
    return PushMessage("share_ready", "공유 링크가 열렸어요", "친구도 동의해서 이제 링크로 회고를 볼 수 있어요.", room_id)


# --- 앱 API ---


def _recap_room(session: Session, room_id: uuid.UUID, user_id: str) -> Room:
    room = _require_member_room(session, str(room_id), user_id, lock=True)
    if room.status != "recap_ready":
        raise _error(status.HTTP_409_CONFLICT, "recap_not_ready", "회고 카드가 생긴 뒤에 공유할 수 있어요.")
    return room


def _require_link(session: Session, room: Room, link_id: uuid.UUID) -> ShareLink:
    link = session.get(ShareLink, str(link_id))
    if link is None or link.room_id != room.id:
        raise _error(status.HTTP_404_NOT_FOUND, "share_link_not_found", "공유 링크를 찾을 수 없어요.")
    return link


@router.get("/rooms/{room_id}/share-links", response_model=ShareLinkState)
def read_share_link(room_id: uuid.UUID, request: Request, user: CurrentUserDep, session: SessionDep) -> ShareLinkState:
    room = _require_member_room(session, str(room_id), user.id)
    link = _live_link(session, room.id)
    return ShareLinkState(link=_link_out(session, request, link, user.id) if link else None)


@router.post("/rooms/{room_id}/share-links", response_model=ShareLinkOut)
def create_share_link(
    room_id: uuid.UUID, request: Request, response: Response, user: CurrentUserDep, session: SessionDep
) -> ShareLinkOut:
    """링크를 만들어요. 이미 있으면 새로 만들지 않고 내 동의를 더해 그 링크를 돌려줘요."""
    room = _recap_room(session, room_id, user.id)
    ensure_partner_present(session, room.id, user.id)
    link = _live_link(session, room.id)
    others = _member_ids(session, room.id) - {user.id}
    if link is None:
        link = ShareLink(
            id=str(uuid.uuid4()),
            room_id=room.id,
            token=secrets.token_urlsafe(32),
            created_by=user.id,
            expires_at=utc_now() + timedelta(days=get_settings().share_link_days),
        )
        session.add(link)
        session.flush()
        _consent(session, link, user.id)
        notify_after_commit(session, others, share_requested(room.id, _nickname(session, user.id)))
        response.status_code = status.HTTP_201_CREATED
    else:
        _accept(session, link, user.id)
    friend = demo_reviewer.friend_in_room(session, room, user.id)
    if friend is not None:
        _consent(session, link, friend)  # 심사 계정이면 가상 친구도 동의해요(KAN-85).
    out = _link_out(session, request, link, user.id)
    session.commit()
    return out


def _accept(session: Session, link: ShareLink, user_id: str) -> None:
    before = link_status(session, link)
    _consent(session, link, user_id)
    if before == "pending_consent" and link_status(session, link) == "active":
        others = _member_ids(session, link.room_id) - {user_id}
        notify_after_commit(session, others, share_ready(link.room_id))


@router.put("/rooms/{room_id}/share-links/{link_id}/consent", response_model=ShareLinkOut)
def consent_share_link(
    room_id: uuid.UUID, link_id: uuid.UUID, request: Request, user: CurrentUserDep, session: SessionDep
) -> ShareLinkOut:
    room = _recap_room(session, room_id, user.id)
    ensure_partner_present(session, room.id, user.id)
    link = _require_link(session, room, link_id)
    if link_status(session, link) in ("revoked", "expired"):
        raise _error(status.HTTP_409_CONFLICT, "share_link_closed", "이미 닫힌 링크예요. 새로 만들어 주세요.")
    _accept(session, link, user.id)
    out = _link_out(session, request, link, user.id)
    session.commit()
    return out


@router.delete("/rooms/{room_id}/share-links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_share_link(room_id: uuid.UUID, link_id: uuid.UUID, user: CurrentUserDep, session: SessionDep) -> Response:
    """링크를 꺼요. 방의 누구든 끌 수 있고, 이미 꺼진 링크여도 오류 없이 끝나요."""
    room = _require_member_room(session, str(room_id), user.id)
    link = _require_link(session, room, link_id)
    if link.revoked_at is None:
        link.revoked_at = utc_now()
        session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- 웹페이지 ---

# 없는 토큰을 1분에 MISS_LIMIT번 넘게 부르면 그 IP를 잠깐 막아요. 서버(머신)마다 따로 세요.
MISS_LIMIT = 30
MISS_WINDOW_SECONDS = 60
_misses: dict[str, deque[float]] = defaultdict(deque)
_misses_lock = threading.Lock()


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _blocked(ip: str) -> bool:
    now = time.monotonic()
    with _misses_lock:
        hits = _misses.get(ip)
        if not hits:
            return False
        while hits and now - hits[0] > MISS_WINDOW_SECONDS:
            hits.popleft()
        if not hits:
            _misses.pop(ip, None)
        return len(hits) >= MISS_LIMIT


def _record_miss(ip: str) -> None:
    with _misses_lock:
        _misses[ip].append(time.monotonic())


def reset_miss_counter() -> None:
    """테스트용."""
    with _misses_lock:
        _misses.clear()


_NO_STORE = {"Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex"}


def _not_found(request: Request) -> HTMLResponse:
    _record_miss(_client_ip(request))
    body = "<h1>볼 수 없는 링크예요</h1><p>링크가 꺼졌거나, 기간이 지났거나, 아직 두 사람이 모두 동의하지 않았어요.</p>"
    response = page("올해 우리는", body, status_code=404, noindex=True)
    response.headers.update(_NO_STORE)
    return response


def _too_many() -> HTMLResponse:
    response = page("올해 우리는", "<h1>잠시 후 다시 열어 주세요</h1>", status_code=429, noindex=True)
    response.headers.update({**_NO_STORE, "Retry-After": str(MISS_WINDOW_SECONDS)})
    return response


def _active_link(session: Session, token: str) -> ShareLink | None:
    if len(token) > 64:
        return None
    link = session.scalar(select(ShareLink).where(ShareLink.token == token))
    if link is None or link_status(session, link) != "active":
        return None
    room = session.get(Room, link.room_id)
    if room is None or room.status != "recap_ready":
        return None
    return link


def _one_each(photos: list[Photo]) -> list[Photo]:
    """사람마다 첫 사진 한 장. 앱의 공개 승인 화면과 회고 카드가 보여 주는 사진과 같아요(KAN-134)."""
    first: dict[str, Photo] = {}
    for photo in photos:
        first.setdefault(photo.user_id, photo)
    return list(first.values())


def _recap_photos(session: Session, room: Room) -> list[tuple[str, list[Photo]]]:
    """(날짜, 사진들) 목록. 두 사람이 모두 「맞아요」한 카드만이고, 사진은 사람마다 한 장이에요."""
    return [
        (state.candidate.event_date.isoformat(), _one_each(state.photos))
        for state in _load_states(session, room)
        if state.status()[0] == "confirmed" and state.photos
    ]


def _date_label(value: str) -> str:
    _, month, day = value.split("-")
    return f"{int(month)}월 {int(day)}일"


@router.get("/s/{token}", response_class=HTMLResponse, include_in_schema=False)
def share_page(token: str, request: Request, session: SessionDep) -> HTMLResponse:
    if _blocked(_client_ip(request)):
        return _too_many()
    link = _active_link(session, token)
    if link is None:
        return _not_found(request)
    room = session.get(Room, link.room_id)
    moments = _recap_photos(session, room)
    if not moments:
        return _not_found(request)

    raw_title = " & ".join(_nickname(session, uid) or "친구" for uid in sorted(_member_ids(session, room.id)))
    title = escape(raw_title)
    year = moments[-1][0][:4]
    base = _base_url(request)
    photo_url = lambda photo: f"{base}/s/{token}/photos/{photo.id}"  # noqa: E731
    cards = "".join(
        f'<section class="card"><p class="date">{_date_label(day)}</p><div class="pair">'
        + "".join(f'<img src="{photo_url(p)}" alt="" loading="lazy">' for p in photos)
        + "</div></section>"
        for day, photos in moments
    )
    description = escape(f"{year}년, {raw_title}이 같은 곳에서 보낸 순간 {len(moments)}개")
    head = (
        f'<meta property="og:title" content="{title}의 올해">'
        f'<meta property="og:description" content="{description}">'
        f'<meta property="og:image" content="{photo_url(moments[0][1][0])}">'
        '<meta property="og:type" content="website">'
        "<style>.card{margin:20px 0}.date{color:#8A817A;font-size:13px;margin:0 0 6px}"
        ".pair{display:grid;grid-template-columns:1fr 1fr;gap:6px}"
        ".pair img{width:100%;aspect-ratio:3/4;object-fit:cover;border-radius:10px;background:#F3EEE9}"
        ".cta{display:block;margin:28px 0 8px;padding:14px;text-align:center;border-radius:12px;"
        "background:#C8643B;color:#fff;text-decoration:none;font-weight:600}</style>"
    )
    body = (
        f"<p class=\"meta\">{year} 올해 우리는</p><h1>{title}의 올해</h1>"
        f"<p>같은 곳에서 보낸 순간 {len(moments)}개를 모았어요.</p>{cards}"
        f'<a class="cta" href="{escape(get_settings().app_store_url)}">올해 우리는 앱으로 우리 회고 만들기</a>'
        '<p class="meta">이 페이지는 두 사람이 모두 동의해서 공개됐어요. 둘 중 한 사람이 언제든 끌 수 있어요. '
        '문제가 있는 페이지는 <a href="mailto:rewindus.team@gmail.com">rewindus.team@gmail.com</a>으로 알려 주세요.</p>'
    )
    response = page(f"{raw_title}의 올해", body, head=head, noindex=True)
    response.headers.update(_NO_STORE)
    return response


@router.get("/s/{token}/photos/{photo_id}", include_in_schema=False)
def share_photo(token: str, photo_id: str, request: Request, session: SessionDep, storage: StorageDep) -> Response:
    if _blocked(_client_ip(request)):
        return _too_many()
    link = _active_link(session, token)
    if link is None:
        return _not_found(request)
    room = session.get(Room, link.room_id)
    photo = next((p for _, photos in _recap_photos(session, room) for p in photos if p.id == photo_id), None)
    if photo is None:
        return _not_found(request)
    try:
        data = storage.download(photo.storage_path)
    except StorageError:
        return Response(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, headers=_NO_STORE)
    return Response(content=data, media_type=photo.content_type, headers=_NO_STORE)


# --- 로그에서 토큰 가리기 ---


class _HideShareTokens(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str) and args[2].startswith("/s/"):
            parts = args[2].split("/")
            parts[2] = "***"
            record.args = (*args[:2], "/".join(parts), *args[3:])
        return True


logging.getLogger("uvicorn.access").addFilter(_HideShareTokens())
