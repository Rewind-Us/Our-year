"""내 정보 API: 약관 동의와 닉네임.

앱은 로그인 직후 GET /me를 불러서 다음 화면을 정해요.

    needs_consent: true  → 01.2 동의 화면
    needs_profile: true  → 닉네임 입력 화면
    둘 다 false          → 홈

- POST /me/consents: 이용약관, 개인정보(필수)와 푸시 알림(선택) 동의를 기록해요.
- PATCH /me: 닉네임을 바꿔요. 보낸 항목만 바꿔요.

사진 서버 분석 동의는 방마다 따로 받기 때문에 여기가 아니라 사진 제출 API에서 다뤄요.
"""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import CurrentUser, get_current_user
from app.db import get_session
from app.models import CONSENT_TYPES, NICKNAME_MAX_LENGTH, Consent, Profile

# 지금 앱이 보여 주는 약관 버전. 약관 내용이 바뀌면 이 값을 올려요.
# 그러면 예전 버전에 동의한 사용자는 needs_consent: true가 되어 다시 동의해요.
CURRENT_POLICY_VERSION = "2026-11"
REQUIRED_CONSENTS = ("terms", "privacy")

ConsentType = Literal["terms", "privacy", "push"]
# 앞뒤 공백을 지운 뒤 1~20자. "  " 같은 빈 닉네임은 422예요.
Nickname = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=NICKNAME_MAX_LENGTH)]

router = APIRouter(prefix="/me", tags=["me"])

CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
SessionDep = Annotated[Session, Depends(get_session)]


# --- 요청과 응답 모양 ---


class ConsentState(BaseModel):
    type: ConsentType
    agreed: bool
    policy_version: str
    decided_at: datetime


class MeResponse(BaseModel):
    id: str
    email: str | None
    nickname: str | None
    needs_consent: bool
    needs_profile: bool
    consents: list[ConsentState]


class ConsentItem(BaseModel):
    type: ConsentType
    policy_version: str
    agreed: bool


class ConsentRequest(BaseModel):
    items: list[ConsentItem] = Field(min_length=1)


class ProfileUpdate(BaseModel):
    nickname: Nickname | None = None


# --- DB 읽고 쓰기 ---


def _latest_consents(session: Session, user_id: str) -> dict[str, Consent]:
    """종류별로 가장 나중에 쌓인 동의 한 줄씩."""
    rows = session.scalars(select(Consent).where(Consent.user_id == user_id).order_by(Consent.id)).all()
    return {row.type: row for row in rows}


def _get_or_create_profile(session: Session, user_id: str) -> Profile:
    profile = session.get(Profile, user_id)
    if profile is not None:
        return profile
    # 처음 로그인한 사람의 요청 두 개(예: 동의 버튼 두 번)가 거의 동시에 오면 둘 다 "프로필 없음"을 보고
    # 같은 user_id로 두 번 만들려 해요. 늦은 쪽은 기본 키 중복으로 실패하니, 그 부분만 되돌리고 이미 만든 것을 써요.
    try:
        with session.begin_nested():
            profile = Profile(user_id=user_id)
            session.add(profile)
    except IntegrityError:
        profile = session.scalars(select(Profile).where(Profile.user_id == user_id)).one()
    return profile


def _needs_consent(latest: dict[str, Consent]) -> bool:
    return not all(
        (row := latest.get(kind)) is not None and row.agreed and row.policy_version == CURRENT_POLICY_VERSION
        for kind in REQUIRED_CONSENTS
    )


def onboarding_state(session: Session, user_id: str) -> tuple[bool, bool]:
    """(needs_consent, needs_profile). 방 API가 "동의와 닉네임을 마쳤는지" 확인할 때도 써요."""
    profile = session.get(Profile, user_id)
    return _needs_consent(_latest_consents(session, user_id)), profile is None or profile.nickname is None


def _build_me(session: Session, user: CurrentUser) -> MeResponse:
    profile = session.get(Profile, user.id)
    latest = _latest_consents(session, user.id)
    needs_consent = _needs_consent(latest)
    nickname = profile.nickname if profile else None
    return MeResponse(
        id=user.id,
        email=user.email,
        nickname=nickname,
        needs_consent=needs_consent,
        needs_profile=nickname is None,
        consents=[
            ConsentState(type=row.type, agreed=row.agreed, policy_version=row.policy_version, decided_at=row.decided_at)
            for kind in CONSENT_TYPES
            if (row := latest.get(kind)) is not None
        ],
    )


def _unprocessable(code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail={"code": code, "message": message},
    )


# --- API ---


@router.get("", response_model=MeResponse)
def read_me(user: CurrentUserDep, session: SessionDep) -> MeResponse:
    """로그인한 내 정보, 닉네임, 동의 현황을 돌려줘요."""
    return _build_me(session, user)


@router.patch("", response_model=MeResponse)
def update_me(body: ProfileUpdate, user: CurrentUserDep, session: SessionDep) -> MeResponse:
    """보낸 항목만 바꿔요. 예: {"nickname": "우경"}"""
    profile = _get_or_create_profile(session, user.id)
    if "nickname" in body.model_fields_set:
        if body.nickname is None:
            raise _unprocessable("nickname_required", "닉네임은 비울 수 없어요.")
        profile.nickname = body.nickname
    session.commit()
    return _build_me(session, user)


@router.post("/consents", response_model=MeResponse, status_code=status.HTTP_201_CREATED)
def record_consents(body: ConsentRequest, user: CurrentUserDep, session: SessionDep) -> MeResponse:
    """동의를 기록해요. 이용약관과 개인정보는 지금 버전에 동의해야 해요. 푸시 알림은 선택이에요."""
    items = {item.type: item for item in body.items}
    if len(items) != len(body.items):
        raise _unprocessable("duplicate_consent", "같은 동의 항목이 두 번 들어 있어요.")
    if any(item.policy_version != CURRENT_POLICY_VERSION for item in body.items):
        raise _unprocessable(
            "policy_version_outdated",
            f"약관 버전이 달라요. 지금 버전은 {CURRENT_POLICY_VERSION}이에요.",
        )
    for kind in REQUIRED_CONSENTS:
        if kind not in items or not items[kind].agreed:
            raise _unprocessable("required_consent_missing", "이용약관과 개인정보 처리에 모두 동의해야 해요.")

    _get_or_create_profile(session, user.id)
    for item in body.items:
        session.add(Consent(user_id=user.id, type=item.type, policy_version=item.policy_version, agreed=item.agreed))
    session.commit()
    return _build_me(session, user)
