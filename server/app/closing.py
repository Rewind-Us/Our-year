"""방 나가기와 계정 삭제 (KAN-48).

규칙(2026-12-05 결정): 2명 방은 누구든(방장이든 친구든) 방을 나가거나 계정을 지우면, 그 방과 방 안의
두 사람 사진(Storage 파일 포함), 제출, 후보, 답, 회고 카드가 모두 지워져요. 남은 사람에게
푸시는 보내지 않고(사이가 틀어져 떠났을 수도 있어서, 12/5 우경 결정), 그 방을 열면 410 room_closed로 조용히 알려요.

    민지: POST /rooms/{id}/leave           → 방 닫힘(left). 우경이 방을 열면 410 room_closed(푸시 없음)
    민지: DELETE /me                       → 민지가 들어간 방을 모두 닫음(account_deleted) + 민지의 정보 모두 삭제
                                             + Apple 연결 끊기(Apple로 가입했으면) + Supabase 로그인 계정 삭제

지금은 정원이 몇 명이든 한 명이 떠나면 방 전체를 닫아요(여러 명 방은 나중에 따로 기획).

지우는 순서
1. 방 줄을 잠그고(SELECT ... FOR UPDATE) 방 안의 사진 파일 위치를 모아요.
2. Storage 파일을 먼저 지워요. 실패하면 503 storage_unavailable이고 DB는 그대로라 다시 누르면 돼요.
3. DB에서 방에 딸린 줄을 모두 지우고, 남은 사람마다 room_closures 한 줄을 남긴 뒤 커밋해요.
계정 삭제는 여기에 Apple 연결 끊기(맨 먼저, 코드가 5분만 유효해서)와 Supabase 계정 삭제(맨 나중)가 붙어요.
중간에 실패해도 다시 부르면 남은 것만 이어서 지워요(이미 지운 것은 건너뜀).
"""

import logging
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.account_services import (
    AppleRevokeResult,
    AppleRevoker,
    AuthAdmin,
    AuthAdminError,
    get_apple_revoker,
    get_auth_admin,
)
from app.auth import CurrentUser, get_current_user
from app.db import get_session
from app.bucket import delete_user_bucket_rows
from app.models import (
    AnalysisConsent,
    Candidate,
    CandidatePhoto,
    CandidateResponse,
    Consent,
    Job,
    Photo,
    Profile,
    PushToken,
    Room,
    RoomClosure,
    RoomMember,
    Shot,
    Submission,
    SubmissionPhoto,
)
from app.rooms import _error, _is_member, _not_room_member, missing_room
from app.storage import PhotoStorage, StorageError, get_photo_storage

logger = logging.getLogger(__name__)

router = APIRouter(tags=["account"])

CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
SessionDep = Annotated[Session, Depends(get_session)]
StorageDep = Annotated[PhotoStorage, Depends(get_photo_storage)]
AuthAdminDep = Annotated[AuthAdmin, Depends(get_auth_admin)]
AppleRevokerDep = Annotated[AppleRevoker | None, Depends(get_apple_revoker)]

ClosureReason = Literal["left", "account_deleted"]


# --- 요청과 응답 모양 ---


class LeaveResponse(BaseModel):
    room_id: str
    closed: bool = Field(description="방이 닫혀 방과 사진이 모두 지워졌으면 true")


class DeleteMeRequest(BaseModel):
    # Apple로 가입한 사람만 보내요. 앱이 삭제 직전에 Apple 로그인을 한 번 더 해서 받은 authorizationCode예요.
    apple_authorization_code: str | None = Field(default=None, max_length=2000)


class DeleteMeResponse(BaseModel):
    deleted: bool
    closed_rooms: int = Field(description="닫은(지운) 방 수")
    apple_revoke: AppleRevokeResult = Field(
        description="revoked(끊음), not_apple_user(Apple 가입 아님), no_code(코드 없음), "
        "not_configured(서버 Apple 설정 없음), failed(Apple 오류)"
    )


# --- 방 닫기 ---


def _storage_unavailable() -> HTTPException:
    return _error(
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "storage_unavailable",
        "사진을 지우지 못했어요. 잠시 후 다시 시도해 주세요.",
    )


def room_photo_paths(session: Session, room_id: str) -> list[str]:
    """방의 사진 파일과 사람 마스크 파일(KAN-45) 경로."""
    rows = session.execute(
        select(Photo.storage_path, Photo.person_mask_path).where(Photo.room_id == room_id).order_by(Photo.id)
    )
    return [path for row in rows for path in row if path]


def delete_room_rows(session: Session, room: Room, leaver_id: str, reason: ClosureReason) -> list[str]:
    """방과 방에 딸린 줄을 모두 지우고, 남은 사람마다 닫힘 기록을 남겨요. 남은 사람 ID 목록을 돌려줘요.

    DB의 on delete cascade에 기대지 않고 직접 지워요(테스트 SQLite는 외래 키를 확인하지 않아서 결과가 같게).
    커밋은 부른 쪽에서 해요. Storage 파일은 부르기 전에 지워 둬야 해요.
    """
    room_id = room.id
    others = [
        user_id
        for user_id in session.scalars(select(RoomMember.user_id).where(RoomMember.room_id == room_id))
        if user_id != leaver_id
    ]
    candidate_ids = select(Candidate.id).where(Candidate.room_id == room_id).scalar_subquery()
    session.execute(delete(CandidateResponse).where(CandidateResponse.room_id == room_id))
    session.execute(delete(CandidatePhoto).where(CandidatePhoto.candidate_id.in_(candidate_ids)))
    session.execute(delete(Candidate).where(Candidate.room_id == room_id))
    session.execute(delete(SubmissionPhoto).where(SubmissionPhoto.room_id == room_id))
    session.execute(delete(Submission).where(Submission.room_id == room_id))
    session.execute(delete(AnalysisConsent).where(AnalysisConsent.room_id == room_id))
    session.execute(delete(Photo).where(Photo.room_id == room_id))
    # rooms.job_id와 jobs.room_id가 서로 가리켜서, 방의 작업 연결을 먼저 끊어요.
    session.execute(update(Room).where(Room.id == room_id).values(job_id=None))
    session.execute(delete(Job).where(Job.room_id == room_id))
    session.execute(delete(RoomMember).where(RoomMember.room_id == room_id))
    session.execute(delete(Room).where(Room.id == room_id))

    for user_id in others:
        if session.get(RoomClosure, (room_id, user_id)) is None:
            session.add(RoomClosure(room_id=room_id, user_id=user_id, reason=reason))
    logger.info("방 %s를 닫았어요(%s, 남은 사람 %d명)", room_id, reason, len(others))
    return others


# --- API ---


@router.post("/rooms/{room_id}/leave", response_model=LeaveResponse)
def leave_room(room_id: uuid.UUID, user: CurrentUserDep, session: SessionDep, storage: StorageDep) -> LeaveResponse:
    """방을 나가요. 방과 두 사람 사진이 모두 지워지고, 친구에게 푸시는 보내지 않아요. 친구가 그 방을 열면 410 room_closed예요.

    되돌릴 수 없어서 앱은 누르기 전에 확인 창을 보여 줘요.
    """
    room = session.get(Room, str(room_id), with_for_update=True)
    if room is None:
        raise missing_room(session, str(room_id), user.id)
    if not _is_member(session, room.id, user.id):
        raise _not_room_member()

    try:
        storage.delete_many(room_photo_paths(session, room.id))
    except StorageError as exc:
        session.rollback()
        raise _storage_unavailable() from exc
    delete_room_rows(session, room, user.id, "left")
    session.commit()
    return LeaveResponse(room_id=str(room_id), closed=True)


@router.delete("/me", response_model=DeleteMeResponse)
def delete_me(
    user: CurrentUserDep,
    session: SessionDep,
    storage: StorageDep,
    auth_admin: AuthAdminDep,
    apple: AppleRevokerDep,
    body: Annotated[DeleteMeRequest | None, Body()] = None,
) -> DeleteMeResponse:
    """계정을 지워요(애플 심사 필수). 되돌릴 수 없어요.

    지우는 것: 내가 들어간 방 모두(친구 사진 포함, 친구에게 푸시는 안 보냄), 내 캡처와 이미지, 버킷리스트와 제안, 우리 버킷리스트, 닉네임, 약관 동의 기록,
    푸시 토큰, 방 닫힘 기록, Supabase 로그인 계정. Apple로 가입했으면 Apple 로그인 연결도 끊어요.
    """
    # 1. Apple 연결 끊기. 코드가 5분만 유효해서 맨 먼저 해요. 실패해도 삭제는 계속해요.
    apple_result: AppleRevokeResult
    code = (body.apple_authorization_code or "").strip() if body else ""
    if not user.signed_in_with_apple:
        apple_result = "not_apple_user"
    elif not code:
        apple_result = "no_code"
        logger.warning("Apple로 가입한 사용자가 authorizationCode 없이 계정을 지웠어요")
    elif apple is None:
        apple_result = "not_configured"
        logger.warning("APPLE_* 설정이 비어 있어 Apple 연결 끊기를 건너뛰었어요")
    else:
        apple_result = "revoked" if apple.revoke_with_code(code) else "failed"

    # 2. 내가 들어간 방을 모두 닫아요. 두 사람이 동시에 지워도 엉키지 않게 방 ID 순서로 잠가요.
    room_ids = sorted(session.scalars(select(RoomMember.room_id).where(RoomMember.user_id == user.id)))
    rooms = [room for room_id in room_ids if (room := session.get(Room, room_id, with_for_update=True)) is not None]
    # 새 캡처가 계정을 지우는 도중에 올라오지 않도록 업로드와 같은 프로필 행을 잠가요.
    session.get(Profile, user.id, with_for_update=True)
    paths = [path for room in rooms for path in room_photo_paths(session, room.id)]
    paths.extend(session.scalars(select(Shot.storage_path).where(Shot.user_id == user.id)))
    try:
        storage.delete_many(paths)
    except StorageError as exc:
        session.rollback()
        raise _storage_unavailable() from exc
    for room in rooms:
        delete_room_rows(session, room, user.id, "account_deleted")

    # 3. 내 정보
    delete_user_bucket_rows(session, user.id)
    shot_ids = select(Shot.id).where(Shot.user_id == user.id)
    session.execute(delete(Job).where(Job.shot_id.in_(shot_ids)))
    session.execute(delete(Shot).where(Shot.user_id == user.id))
    session.execute(delete(PushToken).where(PushToken.user_id == user.id))
    session.execute(delete(RoomClosure).where(RoomClosure.user_id == user.id))
    session.execute(delete(Consent).where(Consent.user_id == user.id))
    session.execute(delete(Profile).where(Profile.user_id == user.id))
    session.commit()

    # 4. 로그인 계정. 실패하면 503이고, 다시 부르면 이 단계만 다시 해요(위 단계는 지울 게 없어 바로 지나가요).
    try:
        auth_admin.delete_user(user.id)
    except AuthAdminError as exc:
        logger.exception("Supabase 로그인 계정을 지우지 못했어요")
        raise _error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "account_delete_failed",
            "계정을 마저 지우지 못했어요. 잠시 후 다시 시도해 주세요.",
        ) from exc

    return DeleteMeResponse(deleted=True, closed_rooms=len(rooms), apple_revoke=apple_result)
