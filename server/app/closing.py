"""방 나가기와 계정 삭제 (KAN-48, 규칙은 12/10 대흠 결정으로 바뀜).

규칙(2026-12-10 대흠 결정, 12/5의 "한 명이 나가면 방 전체 삭제"를 바꿈)
- 나간 사람의 사진(Storage 파일 포함), 제출, 답만 지워요. 앨범(방)은 남은 사람에게 그대로 남아요.
- 남은 사람에게 "친구가 앨범을 나갔어요" 푸시를 보내요.
- 남은 사람도 「앨범에서 나가기」로 나갈 수 있어요. 마지막 사람이 나가면 방이 통째로 지워져요.
- 계정 삭제도 들어간 방마다 똑같이 나가기로 처리해요.

    민지: POST /rooms/{id}/leave   → 민지 사진만 지움. 우경에게 friend_left 푸시. 우경의 방은 partner_left=true
    우경: POST /rooms/{id}/leave   → 마지막 사람이라 방과 남은 사진 모두 지움
    민지: DELETE /me               → 민지가 들어간 방마다 위처럼 나가기 + 민지 정보 모두 삭제
                                     + Apple 연결 끊기(Apple로 가입했으면) + Supabase 로그인 계정 삭제

친구가 나간 뒤 남은 사람의 방
- 분석 전(첫 회차, 사진 고르는 중)에 나갔으면: 자리만 비어요. 같은 초대 코드로 다른 친구가 들어올 수 있어요.
- 분석이 시작된 뒤에 나갔으면: 두 사람이 모두 「맞아요」한 회고 카드만 남기고(남은 사람 사진만),
  끝나지 않은 후보와 분석 작업은 지워요. 방 상태는 recap_ready(남은 카드 있음) 또는 no_candidates예요.
  room_closures에 남은 사람 줄을 남겨 "친구가 나간 방"으로 표시하고(방 응답의 partner_left),
  그 방은 보기만 할 수 있어요(사진 올리기, 제출, 공개·확인 답, 다시 고르기는 409 partner_left). 새 사람도 못 들어와요.

지우는 순서
1. 방 줄을 잠그고(SELECT ... FOR UPDATE) 지울 사진 파일 위치를 모아요.
2. Storage 파일을 먼저 지워요. 실패하면 503 storage_unavailable이고 DB는 그대로라 다시 누르면 돼요.
3. DB에서 나간 사람의 줄을 지우고 커밋해요. 커밋한 뒤에 남은 사람에게 푸시를 보내요.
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
    AppleRevoker,
    AppleRevokeResult,
    AuthAdmin,
    AuthAdminError,
    get_apple_revoker,
    get_auth_admin,
)
from app.auth import CurrentUser, get_current_user
from app.bucket import delete_user_bucket_rows
from app.candidates import _load_states
from app.db import get_session
from app.demo_reviewer import demo_friend_for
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
    ShareLink,
    ShareLinkConsent,
    Shot,
    Submission,
    SubmissionPhoto,
)
from app.photo_times import delete_photo_times
from app.push import friend_left, notify_after_commit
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
    closed: bool = Field(description="마지막 사람이 나가 방과 사진이 모두 지워졌으면 true. 친구가 남아 있으면 false")


class DeleteMyPhotosResponse(BaseModel):
    deleted_photos: int = Field(description="지운 사진 수(모든 앨범 합)")
    rooms: int = Field(description="사진을 지운 앨범 수")


class DeleteMeRequest(BaseModel):
    # Apple로 가입한 사람만 보내요. 앱이 삭제 직전에 Apple 로그인을 한 번 더 해서 받은 authorizationCode예요.
    apple_authorization_code: str | None = Field(default=None, max_length=2000)


class DeleteMeResponse(BaseModel):
    deleted: bool
    closed_rooms: int = Field(description="나간 방 수(친구가 남은 방 포함)")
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


def member_photo_paths(session: Session, room_id: str, user_id: str) -> list[str]:
    """한 사람이 방에 올린 사진 파일과 사람 마스크 파일 경로."""
    rows = session.execute(
        select(Photo.storage_path, Photo.person_mask_path)
        .where(Photo.room_id == room_id, Photo.user_id == user_id)
        .order_by(Photo.id)
    )
    return [path for row in rows for path in row if path]


def _other_member_ids(session: Session, room_id: str, user_id: str) -> list[str]:
    return [
        uid
        for uid in session.scalars(
            select(RoomMember.user_id).where(RoomMember.room_id == room_id).order_by(RoomMember.seat)
        )
        if uid != user_id
    ]


def _staying_member_ids(session: Session, room_id: str, leaver_id: str) -> list[str]:
    """leaver_id가 나간 뒤 방에 남는 진짜 사람.

    심사용 가상 친구(app/demo_reviewer.py)는 빼요. 가상 친구의 사진은 심사 계정 사진을 잘라 만든 사본이라,
    가상 친구를 남은 사람으로 치면 심사 계정이 탈퇴해도 그 사람 사진의 사본이 남아요(KAN-91).
    """
    demo_friend = demo_friend_for(session, leaver_id)
    return [uid for uid in _other_member_ids(session, room_id, leaver_id) if uid != demo_friend]


def paths_to_delete(session: Session, room: Room, user_id: str) -> list[str]:
    """나갈 때 지울 파일. 마지막 사람이면 방의 모든 사진, 아니면 내 사진만."""
    if _staying_member_ids(session, room.id, user_id):
        return member_photo_paths(session, room.id, user_id)
    return room_photo_paths(session, room.id)


def remove_member(session: Session, room: Room, leaver_id: str, reason: ClosureReason) -> bool:
    """방에서 한 사람을 빼요. 마지막 사람이면 방을 통째로 지우고 True를 돌려줘요.

    친구가 남으면 나간 사람의 사진, 제출, 답만 지우고 남은 사람에게 friend_left 푸시를 예약해요.
    커밋은 부른 쪽에서 해요. Storage 파일은 부르기 전에 지워 둬야 해요(paths_to_delete).
    """
    room_id = room.id
    others = _staying_member_ids(session, room_id, leaver_id)
    if not others:
        delete_room_rows(session, room, leaver_id, reason)
        return True

    leaver = session.get(Profile, leaver_id)
    nickname = leaver.nickname if leaver else None
    before_analysis = room.status == "awaiting_submission" and room.round == 1
    keep: set[str] = set()
    if not before_analysis:
        # 두 사람이 모두 「맞아요」한 이번 회차 카드만 남겨요. 나머지 후보는 이제 끝낼 수 없어서 지워요.
        keep = {state.candidate.id for state in _load_states(session, room) if state.status()[0] == "confirmed"}
        drop = select(Candidate.id).where(Candidate.room_id == room_id, Candidate.id.not_in(keep))
        drop_ids = list(session.scalars(drop))
        if drop_ids:
            session.execute(delete(CandidateResponse).where(CandidateResponse.candidate_id.in_(drop_ids)))
            session.execute(delete(CandidatePhoto).where(CandidatePhoto.candidate_id.in_(drop_ids)))
            session.execute(delete(Candidate).where(Candidate.id.in_(drop_ids)))
        # 분석 작업도 지워요. 워커가 돌리던 중이면 작업이 없어진 걸 보고 그만둬요.
        session.execute(update(Room).where(Room.id == room_id).values(job_id=None))
        session.execute(delete(Job).where(Job.room_id == room_id))

    leaver_photos = select(Photo.id).where(Photo.room_id == room_id, Photo.user_id == leaver_id).scalar_subquery()
    session.execute(
        delete(CandidateResponse).where(CandidateResponse.room_id == room_id, CandidateResponse.user_id == leaver_id)
    )
    session.execute(delete(CandidatePhoto).where(CandidatePhoto.photo_id.in_(leaver_photos)))
    session.execute(
        delete(SubmissionPhoto).where(SubmissionPhoto.room_id == room_id, SubmissionPhoto.user_id == leaver_id)
    )
    session.execute(delete(Submission).where(Submission.room_id == room_id, Submission.user_id == leaver_id))
    session.execute(
        delete(AnalysisConsent).where(AnalysisConsent.room_id == room_id, AnalysisConsent.user_id == leaver_id)
    )
    session.execute(delete(Photo).where(Photo.room_id == room_id, Photo.user_id == leaver_id))
    # 분석이 시작된 뒤에 나갔으면 다시 고를 수 없어서 남은 사람의 시각 목록도 필요 없어요.
    delete_photo_times(session, room_id, leaver_id if before_analysis else None)
    # 나간 사람이 앨범에서 "친구가 나갔어요" 표시를 받았던 줄도 지워요(둘 다 나간 경우는 위에서 방째 지움).
    session.execute(delete(RoomClosure).where(RoomClosure.room_id == room_id, RoomClosure.user_id == leaver_id))
    _delete_share_links(session, room_id)
    session.execute(delete(RoomMember).where(RoomMember.room_id == room_id, RoomMember.user_id == leaver_id))

    session.refresh(room)
    if room.created_by == leaver_id:
        # 방장이 나가면 남은 사람이 방장이에요. 방장 계정이 지워질 때 DB cascade로 방이 지워지지 않게요.
        room.created_by = others[0]
    if not before_analysis:
        room.status = "recap_ready" if keep else "no_candidates"
        for user_id in others:
            if session.get(RoomClosure, (room_id, user_id)) is None:
                session.add(RoomClosure(room_id=room_id, user_id=user_id, reason=reason))
    notify_after_commit(session, others, friend_left(room_id, nickname))
    logger.info("방 %s에서 한 사람이 나갔어요(%s, 남은 사람 %d명)", room_id, reason, len(others))
    return False


def _delete_share_links(session: Session, room_id: str) -> None:
    """방의 회고 공유 링크를 지워요(KAN-78). 한 사람이 나가면 그 사람이 동의했던 링크도 더는 열리면 안 돼요."""
    link_ids = select(ShareLink.id).where(ShareLink.room_id == room_id).scalar_subquery()
    session.execute(delete(ShareLinkConsent).where(ShareLinkConsent.link_id.in_(link_ids)))
    session.execute(delete(ShareLink).where(ShareLink.room_id == room_id))


def delete_room_rows(session: Session, room: Room, leaver_id: str, reason: ClosureReason) -> list[str]:
    """방과 방에 딸린 줄을 모두 지우고, 남은 사람마다 닫힘 기록을 남겨요. 남은 사람 ID 목록을 돌려줘요.

    DB의 on delete cascade에 기대지 않고 직접 지워요(테스트 SQLite는 외래 키를 확인하지 않아서 결과가 같게).
    커밋은 부른 쪽에서 해요. Storage 파일은 부르기 전에 지워 둬야 해요.
    """
    room_id = room.id
    others = _staying_member_ids(session, room_id, leaver_id)
    candidate_ids = select(Candidate.id).where(Candidate.room_id == room_id).scalar_subquery()
    session.execute(delete(CandidateResponse).where(CandidateResponse.room_id == room_id))
    session.execute(delete(CandidatePhoto).where(CandidatePhoto.candidate_id.in_(candidate_ids)))
    session.execute(delete(Candidate).where(Candidate.room_id == room_id))
    session.execute(delete(SubmissionPhoto).where(SubmissionPhoto.room_id == room_id))
    session.execute(delete(Submission).where(Submission.room_id == room_id))
    session.execute(delete(AnalysisConsent).where(AnalysisConsent.room_id == room_id))
    session.execute(delete(Photo).where(Photo.room_id == room_id))
    delete_photo_times(session, room_id)
    # rooms.job_id와 jobs.room_id가 서로 가리켜서, 방의 작업 연결을 먼저 끊어요.
    session.execute(update(Room).where(Room.id == room_id).values(job_id=None))
    session.execute(delete(Job).where(Job.room_id == room_id))
    _delete_share_links(session, room_id)
    session.execute(delete(RoomMember).where(RoomMember.room_id == room_id))
    session.execute(delete(Room).where(Room.id == room_id))
    # 친구가 먼저 나가 남아 있던 "친구가 나갔어요" 표시도 지워요. 방이 없으니 아무도 볼 일이 없어요.
    session.execute(delete(RoomClosure).where(RoomClosure.room_id == room_id, RoomClosure.user_id == leaver_id))

    for user_id in others:
        if session.get(RoomClosure, (room_id, user_id)) is None:
            session.add(RoomClosure(room_id=room_id, user_id=user_id, reason=reason))
    logger.info("방 %s를 닫았어요(%s, 남은 사람 %d명)", room_id, reason, len(others))
    return others


def delete_member_photos(session: Session, room: Room, user_id: str) -> int:
    """방에서 한 사람이 올린 사진만 지우고, 그 사람은 방에 그대로 남겨요. 지운 사진 수를 돌려줘요.

    - 내 사진, 제출, 분석 동의를 지워요. 친구의 사진과 제출은 그대로예요.
    - 두 사람이 모두 「맞아요」한 이번 회차 카드는 남겨요(친구 사진만 남음). 사진이 하나도 안 남는 카드와
      끝나지 않은 후보, 지난 회차 후보, 분석 작업은 지워요.
    - 남은 카드가 있으면 방은 recap_ready예요. 없으면 다시 고를 수 있게 awaiting_submission으로 돌아가요.
      분석이 시작된 뒤였으면 회차(round)를 1 올려요(다시 고르기와 같아요). 친구가 나간 방은 보기만 할 수 있어서
      awaiting_submission 대신 no_candidates가 돼요.
    커밋은 부른 쪽에서 해요. Storage 파일은 부르기 전에 지워 둬야 해요(member_photo_paths).
    """
    room_id = room.id
    my_photo_ids = list(session.scalars(select(Photo.id).where(Photo.room_id == room_id, Photo.user_id == user_id)))
    before_analysis = room.status == "awaiting_submission"
    alone = not _other_member_ids(session, room_id, user_id)

    keep: set[str] = set()
    if room.status in ("reviewing", "recap_ready"):
        for state in _load_states(session, room):
            if state.status()[0] != "confirmed":
                continue
            if any(photo.user_id != user_id for photo in state.photos):
                keep.add(state.candidate.id)
    drop_ids = list(
        session.scalars(select(Candidate.id).where(Candidate.room_id == room_id, Candidate.id.not_in(keep)))
    )
    if drop_ids:
        session.execute(delete(CandidateResponse).where(CandidateResponse.candidate_id.in_(drop_ids)))
        session.execute(delete(CandidatePhoto).where(CandidatePhoto.candidate_id.in_(drop_ids)))
        session.execute(delete(Candidate).where(Candidate.id.in_(drop_ids)))
    if my_photo_ids:
        session.execute(delete(CandidatePhoto).where(CandidatePhoto.photo_id.in_(my_photo_ids)))
    if not before_analysis:
        # 분석 작업도 지워요. 워커가 돌리던 중이면 작업이 없어진 걸 보고 그만둬요.
        session.execute(update(Room).where(Room.id == room_id).values(job_id=None))
        session.execute(delete(Job).where(Job.room_id == room_id))

    session.execute(
        delete(SubmissionPhoto).where(SubmissionPhoto.room_id == room_id, SubmissionPhoto.user_id == user_id)
    )
    session.execute(delete(Submission).where(Submission.room_id == room_id, Submission.user_id == user_id))
    session.execute(
        delete(AnalysisConsent).where(AnalysisConsent.room_id == room_id, AnalysisConsent.user_id == user_id)
    )
    session.execute(delete(Photo).where(Photo.room_id == room_id, Photo.user_id == user_id))
    delete_photo_times(session, room_id, user_id)

    session.refresh(room)
    if keep:
        room.status = "recap_ready"
    elif not before_analysis:
        if alone and session.get(RoomClosure, (room_id, user_id)) is not None:
            room.status = "no_candidates"
        else:
            room.status = "awaiting_submission"
            room.round += 1
    logger.info(
        "방 %s에서 한 사람의 사진 %d장을 지웠어요(남은 카드 %d개)",
        room_id,
        len(my_photo_ids),
        len(keep),
    )
    return len(my_photo_ids)


# --- API ---


@router.post("/rooms/{room_id}/leave", response_model=LeaveResponse)
def leave_room(room_id: uuid.UUID, user: CurrentUserDep, session: SessionDep, storage: StorageDep) -> LeaveResponse:
    """앨범(방)에서 나가요. 내 사진만 지워지고 앨범은 친구에게 남아요. 친구에게 friend_left 푸시가 가요.

    마지막 사람이 나가면 방과 남은 사진이 모두 지워져요. 되돌릴 수 없어서 앱은 누르기 전에 확인 창을 보여 줘요.
    """
    room = session.get(Room, str(room_id), with_for_update=True)
    if room is None:
        raise missing_room(session, str(room_id), user.id)
    if not _is_member(session, room.id, user.id):
        raise _not_room_member()

    try:
        storage.delete_many(paths_to_delete(session, room, user.id))
    except StorageError as exc:
        session.rollback()
        raise _storage_unavailable() from exc
    closed = remove_member(session, room, user.id, "left")
    session.commit()
    return LeaveResponse(room_id=str(room_id), closed=closed)


@router.delete("/me/photos", response_model=DeleteMyPhotosResponse)
def delete_my_photos(user: CurrentUserDep, session: SessionDep, storage: StorageDep) -> DeleteMyPhotosResponse:
    """내가 모든 앨범에 올린 사진을 지워요(내 정보 「올린 사진 모두 삭제」, 12/10 대흠 결정). 되돌릴 수 없어요.

    앨범에서 나가지 않아요. 친구에게 푸시도 보내지 않아요. 캡처(저장만 했던 올해)는 지우지 않아요.
    규칙은 delete_member_photos를 봐요. 다시 부르면 지울 게 없어 0장으로 끝나요.
    """
    room_ids = sorted(session.scalars(select(RoomMember.room_id).where(RoomMember.user_id == user.id)))
    rooms = [room for room_id in room_ids if (room := session.get(Room, room_id, with_for_update=True)) is not None]
    paths = [path for room in rooms for path in member_photo_paths(session, room.id, user.id)]
    try:
        storage.delete_many(paths)
    except StorageError as exc:
        session.rollback()
        raise _storage_unavailable() from exc
    deleted = 0
    touched = 0
    for room in rooms:
        count = delete_member_photos(session, room, user.id)
        deleted += count
        touched += 1 if count else 0
    session.commit()
    return DeleteMyPhotosResponse(deleted_photos=deleted, rooms=touched)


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

    지우는 것: 들어간 방마다 나가기(내 사진만 지우고 친구에게 friend_left 푸시, 혼자 남은 방은 통째로),
    내 캡처와 이미지, 버킷리스트와 제안, 우리 버킷리스트, 닉네임, 약관 동의 기록,
    푸시 토큰, 방 닫힘 기록, Supabase 로그인 계정. Apple로 가입했으면 Apple 로그인 연결도 끊어요.
    표마다 어떻게 지우는지는 docs/data-deletion.md에 있어요. 새 표를 만들면 tests/test_data_deletion.py가 알려 줘요.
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

    # 2. 내가 들어간 방마다 나가요. 두 사람이 동시에 지워도 엉키지 않게 방 ID 순서로 잠가요.
    room_ids = sorted(session.scalars(select(RoomMember.room_id).where(RoomMember.user_id == user.id)))
    rooms = [room for room_id in room_ids if (room := session.get(Room, room_id, with_for_update=True)) is not None]
    # 새 캡처가 계정을 지우는 도중에 올라오지 않도록 업로드와 같은 프로필 행을 잠가요.
    session.get(Profile, user.id, with_for_update=True)
    paths = [path for room in rooms for path in paths_to_delete(session, room, user.id)]
    paths.extend(session.scalars(select(Shot.storage_path).where(Shot.user_id == user.id, Shot.storage_path.is_not(None))))
    try:
        storage.delete_many(paths)
    except StorageError as exc:
        session.rollback()
        raise _storage_unavailable() from exc
    for room in rooms:
        remove_member(session, room, user.id, "account_deleted")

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
