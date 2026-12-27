"""사진 올리기와 제출 API.

방에 들어간 두 사람이 각자 사진을 골라 올리고 제출해요. 두 번째 제출이 끝나면 분석 작업이 하나 생겨요.

    우경: POST /rooms/{id}/photos  ×N   사진 한 장씩 올리기(축소본, 촬영 시각). 실패한 사진만 다시 올리면 돼요.
    우경: POST /rooms/{id}/submit       photo_ids 제출 → 우경 submitted, 방은 그대로 awaiting_submission
    민지: POST /rooms/{id}/photos  ×N
    민지: POST /rooms/{id}/submit       두 번째 제출 → 작업 하나 생성, 방 analyzing, 응답에 job_id
    서버: 분석(워커 또는 응답 뒤 API 서버) → 방 reviewing 또는 no_candidates (app/worker.py, app/analysis.py)
    둘 다: GET /jobs/{job_id}, GET /rooms/{id}

    분석 실패(analysis_failed)   POST /rooms/{id}/analysis/retry  같은 사진으로 새 작업, 방 analyzing
    후보 없음(no_candidates) 등  POST /rooms/{id}/reselect        누른 사람만 다시 골라요. round +1, 친구 제출은 그대로

- 같은 client_photo_id로 다시 올리면 새로 만들지 않고 처음 올린 사진을 돌려줘요(200). 새로 만들면 201.
- 사진을 저장소로 보내는 동안에는 DB 연결을 놓아요. 기록 직전에 방 줄을 잠그고 올릴 수 있는지 다시 확인하고,
  기록하지 못하면 올린 파일을 지워요(KAN-146).
- 같은 photo_ids로 다시 제출하면 처음 결과를 그대로 돌려줘요. 다른 목록이면 409 already_submitted.
- 두 사람이 거의 동시에 제출해도 방 줄을 잠그고(SELECT ... FOR UPDATE) 차례로 처리해서 작업은 하나만 생겨요.
- 제출 한도는 설정값 PHOTO_LIMIT(기본 60), 올리기 한도는 PHOTO_UPLOAD_LIMIT(기본 120)예요(KAN-42).
  올리기 한도가 넉넉해서 올린 뒤 다른 사진으로 바꿔 골라도 돼요. 제출에 안 넣은 사진은 분석에 쓰지 않아요.
- 제출할 때 사진 분석 동의(consent: true)를 받아 analysis_consents에 기록해요. 없거나 false면 422예요.
- 위치 정보는 받지 않아요. 촬영 시각만 받고, 파일 안의 EXIF(GPS 등)는 저장 전에 지워요(app/image_meta.py).
- 저장 전에 긴 변을 1280px(PHOTO_MAX_EDGE)까지 줄여요(app/image_resize.py, KAN-42).
- 사람 마스크(person_mask, 흑백 PNG)를 같이 보낼 수 있어요(선택, KAN-45). 분석에서 사람 부분을 빼고 배경만 비교해요.
  사진 옆 {사진 ID}.mask.png로 저장해요. 확인 규칙은 app/person_mask.py에 있어요.
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app import demo_reviewer
from app.analysis import expire_stale_analysis, run_fake_analysis
from app.auth import CurrentUser, get_current_user
from app.config import Settings, get_settings
from app.db import get_session, get_sessionmaker
from app.image_meta import ImageMetadataError, strip_metadata
from app.image_resize import shrink_image
from app.models import (
    CLIENT_PHOTO_ID_MAX_LENGTH,
    AnalysisConsent,
    Job,
    Photo,
    Profile,
    Room,
    RoomMember,
    Submission,
    SubmissionPhoto,
)
from app.person_mask import PersonMaskError, image_size, mask_path, prepare_person_mask
from app.push import friend_submitted, notify_after_commit
from app.rooms import RoomResponse, _build_room, _error, _is_member, _not_room_member, ensure_partner_present, missing_room
from app.storage import PhotoStorage, StorageError, get_photo_storage
from app.worker_wake import prewarm_worker, wake_worker

logger = logging.getLogger(__name__)

router = APIRouter(tags=["photos"])

CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
StorageDep = Annotated[PhotoStorage, Depends(get_photo_storage)]
SessionMakerDep = Annotated[sessionmaker[Session], Depends(get_sessionmaker)]


# --- 요청과 응답 모양 ---


class PhotoUploaded(BaseModel):
    photo_id: str
    client_photo_id: str
    # 사람 마스크를 저장했는지. 같은 client_photo_id로 다시 올린 경우 처음 올릴 때 기준이에요(KAN-45).
    person_mask: bool = False


def _uploaded(photo: Photo) -> PhotoUploaded:
    return PhotoUploaded(
        photo_id=photo.id, client_photo_id=photo.client_photo_id, person_mask=photo.person_mask_path is not None
    )


class SubmitRequest(BaseModel):
    # 한도(PHOTO_LIMIT)는 코드에서 확인해 photo_count_out_of_range로 알려 줘요. 1000은 터무니없는 요청만 막는 값이에요.
    photo_ids: list[str] = Field(max_length=1000)
    # 사진 분석 동의. true여야 제출돼요. 빠지거나 false면 422 analysis_consent_required.
    consent: bool | None = None


# --- 오류 ---


def _invalid_room_state() -> Exception:
    return _error(
        status.HTTP_409_CONFLICT, "invalid_room_state", "지금은 이 요청을 할 수 없어요. 방을 다시 불러와 주세요."
    )


def _already_submitted() -> Exception:
    return _error(status.HTTP_409_CONFLICT, "already_submitted", "이미 사진을 제출했어요.")


def _photo_count_out_of_range(limit: int) -> Exception:
    return _error(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "photo_count_out_of_range",
        f"사진은 1장부터 {limit}장까지 고를 수 있어요.",
    )


def _upload_limit_reached(limit: int) -> Exception:
    return _error(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "photo_count_out_of_range",
        f"이 방에는 사진을 {limit}장까지 올릴 수 있어요.",
    )


def _invalid_photo(message: str = "이 방에 올린 내 사진만 제출할 수 있어요.") -> Exception:
    return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid_photo", message)


# --- 사진 파일 확인 ---

# 파일 앞부분(매직 넘버)으로 종류를 확인해요. 앱이 보낸 Content-Type이나 파일 이름은 믿지 않아요.
_HEIF_BRANDS = {b"heic", b"heix", b"hevc", b"heim", b"heis", b"mif1", b"msf1"}


def sniff_image_type(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[4:8] == b"ftyp" and data[8:12] in _HEIF_BRANDS:
        return "image/heic"
    return None


_EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/heic": "heic"}


def parse_captured_at(raw: str | None) -> datetime | None:
    """ "2026-12-14T10:20:00+09:00" → UTC 시각. 비었으면 None(촬영 시각 모름). 시간대가 없으면 422."""
    if raw is None or not raw.strip():
        return None
    try:
        value = datetime.fromisoformat(raw.strip())
        if value.tzinfo is None:
            raise ValueError
        return value.astimezone(UTC)
    except (ValueError, OverflowError) as exc:
        raise _error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "validation_error",
            "촬영 시각은 시간대가 들어간 ISO 8601이어야 해요. 예: 2026-12-14T10:20:00+09:00",
        ) from exc


def prepare_photo(file: UploadFile, settings: Settings, *, max_edge: int) -> tuple[bytes, str, str]:
    """크기와 형식을 확인하고 메타데이터를 지운 파일, MIME 타입, 확장자를 돌려줘요."""
    data = file.file.read(settings.photo_max_bytes + 1)
    if len(data) > settings.photo_max_bytes:
        raise _error(
            status.HTTP_413_CONTENT_TOO_LARGE,
            "photo_too_large",
            f"사진 한 장은 {settings.photo_max_bytes // (1024 * 1024)}MB까지 올릴 수 있어요.",
        )
    content_type = sniff_image_type(data)
    if content_type is None:
        raise _error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "unsupported_image",
            "JPEG, PNG, WebP, HEIC 사진만 올릴 수 있어요.",
        )

    # 긴 변을 줄이고 회전 표시대로 돌려요(app/image_resize.py).
    # EXIF의 회전 표시를 읽어야 해서 메타데이터를 지우기 전에 해요.
    data = shrink_image(data, content_type, max_edge)
    # 위치(GPS) 같은 숨은 정보를 지운 파일만 저장해요. 구조를 읽지 못하는 파일은 받지 않아요(app/image_meta.py).
    try:
        data = strip_metadata(data, content_type)
    except ImageMetadataError as exc:
        raise _error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "unsupported_image",
            "사진 파일을 읽지 못했어요. 다른 사진으로 다시 올려 주세요.",
        ) from exc
    return data, content_type, _EXTENSIONS[content_type]


def read_person_mask(file: UploadFile, photo_data: bytes, settings: Settings) -> bytes:
    """사람 마스크를 확인해 저장할 PNG를 돌려줘요. 크기, 형식, 사진과 비율을 봐요(app/person_mask.py)."""
    data = file.file.read(settings.person_mask_max_bytes + 1)
    if len(data) > settings.person_mask_max_bytes:
        raise _error(
            status.HTTP_413_CONTENT_TOO_LARGE,
            "person_mask_too_large",
            f"사람 마스크는 {settings.person_mask_max_bytes // 1024}KB까지 올릴 수 있어요.",
        )
    try:
        return prepare_person_mask(data, image_size(photo_data), settings.photo_max_edge)
    except PersonMaskError as exc:
        too_large = exc.code == "person_mask_too_large"
        code = status.HTTP_413_CONTENT_TOO_LARGE if too_large else status.HTTP_422_UNPROCESSABLE_CONTENT
        raise _error(code, exc.code, exc.message) from exc


# --- DB 읽기 ---


def _require_member_room(session: Session, room_id: str, user_id: str, *, lock: bool = False) -> Room:
    room = session.get(Room, room_id, with_for_update=lock)
    if room is None:
        raise missing_room(session, room_id, user_id)
    if not _is_member(session, room.id, user_id):
        raise _not_room_member()
    return room


def _my_photo_count(session: Session, room_id: str, user_id: str) -> int:
    return (
        session.scalar(
            select(func.count()).select_from(Photo).where(Photo.room_id == room_id, Photo.user_id == user_id)
        )
        or 0
    )


def _find_photo(session: Session, room_id: str, user_id: str, client_photo_id: str) -> Photo | None:
    return session.scalar(
        select(Photo).where(
            Photo.room_id == room_id,
            Photo.user_id == user_id,
            Photo.client_photo_id == client_photo_id,
        )
    )


def _submitted_photo_ids(session: Session, room_id: str, user_id: str) -> set[str]:
    return set(
        session.scalars(
            select(SubmissionPhoto.photo_id).where(
                SubmissionPhoto.room_id == room_id, SubmissionPhoto.user_id == user_id
            )
        )
    )


def _normalize_ids(photo_ids: list[str]) -> set[str] | None:
    """사진 ID를 DB에 저장된 모양(소문자, 하이픈)으로 맞춰요. ID 모양이 아닌 값이 있으면 None."""
    try:
        return {str(uuid.UUID(photo_id)) for photo_id in photo_ids}
    except ValueError:
        return None


# --- API ---


@router.post(
    "/rooms/{room_id}/photos",
    response_model=PhotoUploaded,
    status_code=status.HTTP_201_CREATED,
    responses={200: {"description": "같은 client_photo_id로 이미 올린 사진", "model": PhotoUploaded}},
)
def upload_photo(
    room_id: uuid.UUID,
    response: Response,
    background_tasks: BackgroundTasks,
    user: CurrentUserDep,
    session: SessionDep,
    settings: SettingsDep,
    storage: StorageDep,
    client_photo_id: Annotated[str, Form(min_length=1, max_length=CLIENT_PHOTO_ID_MAX_LENGTH)],
    file: Annotated[UploadFile, File(description="사진 축소본(JPEG, PNG, WebP, HEIC)")],
    captured_at: Annotated[str | None, Form(description="촬영 시각. 시간대 포함 ISO 8601, 모르면 비워요")] = None,
    person_mask: Annotated[
        UploadFile | None,
        File(description="선택. 사람 마스크 흑백 PNG(사람=흰색). 사진을 세운 방향 그대로, 같은 비율"),
    ] = None,
) -> PhotoUploaded:
    """사진 한 장(축소본)을 올려요. 같은 client_photo_id로 다시 올리면 처음 올린 사진을 돌려줘요.

    person_mask를 같이 보내면 분석에서 사람 부분을 빼요(KAN-45). 안 보내면 마스크 없이 분석해요.
    """
    room_key = str(room_id)
    existing, _ = _check_can_upload(session, room_key, user.id, client_photo_id, settings)
    # 사진을 줄이고 저장소로 보내는 동안(사진마다 최대 몇 초) DB 연결을 놓아요(KAN-146). 잡고 있으면 앱이 4장씩
    # 동시에 올릴 때 4명만 겹쳐도 연결(최대 15개)이 모자라요. 세션은 다음에 DB를 쓸 때 연결을 다시 빌려요.
    session.close()
    if existing is not None:
        response.status_code = status.HTTP_200_OK
        return _uploaded(existing)

    captured = parse_captured_at(captured_at)
    data, content_type, extension = prepare_photo(file, settings, max_edge=settings.photo_max_edge)
    # 마스크는 저장할 사진(줄이고 세운 뒤)과 비율을 비교해요. 문제가 있으면 사진도 저장하지 않아요.
    mask = read_person_mask(person_mask, data, settings) if person_mask is not None else None

    photo_id = str(uuid.uuid4())
    path = f"{room_key}/{user.id}/{photo_id}.{extension}"
    person_mask_path = mask_path(path) if mask is not None else None
    paths = [path] if person_mask_path is None else [path, person_mask_path]
    try:
        storage.upload(path, data, content_type)
        if mask is not None:
            storage.upload(person_mask_path, mask, "image/png")
    except StorageError as exc:
        _remove_files(storage, paths)  # 파일은 들어갔는데 답만 못 받은 경우도 있어요.
        raise _error(status.HTTP_503_SERVICE_UNAVAILABLE, "storage_unavailable", str(exc)) from exc

    photo = Photo(
        id=photo_id,
        room_id=room_key,
        user_id=user.id,
        client_photo_id=client_photo_id,
        storage_path=path,
        content_type=content_type,
        size_bytes=len(data),
        captured_at=captured,
        person_mask_path=person_mask_path,
    )
    try:
        existing, my_count = _save_new_photo(session, photo, settings)
    except Exception:
        # 그사이 방을 나갔거나, 제출했거나, 한도가 찼거나, DB 연결을 얻지 못했어요.
        session.rollback()
        _remove_files(storage, paths)
        raise
    if existing is not None:  # 같은 사진이 먼저 들어왔어요.
        session.close()
        _remove_files(storage, paths)
        response.status_code = status.HTTP_200_OK
        return _uploaded(existing)
    try:
        session.commit()
    except Exception:
        session.rollback()
        if _surely_not_saved(session, photo_id):
            _remove_files(storage, paths)
        raise
    if my_count == 0:
        _prewarm_worker(background_tasks, settings)  # 이 사람의 첫 사진이면 워커를 미리 켜요(KAN-101).
    return PhotoUploaded(photo_id=photo_id, client_photo_id=client_photo_id, person_mask=mask is not None)


def _check_can_upload(
    session: Session, room_id: str, user_id: str, client_photo_id: str, settings: Settings, *, lock: bool = False
) -> tuple[Photo | None, int]:
    """지금 이 방에 사진을 올릴 수 있는지 봐요. (같은 client_photo_id로 이미 올린 사진, 내 사진 수)를 돌려줘요."""
    room = _require_member_room(session, room_id, user_id, lock=lock)
    ensure_partner_present(session, room.id, user_id)
    my_count = _my_photo_count(session, room.id, user_id)
    existing = _find_photo(session, room.id, user_id, client_photo_id)
    if existing is not None:
        return existing, my_count
    if session.get(Submission, (room.id, user_id)) is not None:
        raise _already_submitted()
    if room.status != "awaiting_submission":
        raise _invalid_room_state()
    if my_count >= settings.photo_upload_limit:
        raise _upload_limit_reached(settings.photo_upload_limit)
    return None, my_count


def _save_new_photo(session: Session, photo: Photo, settings: Settings) -> tuple[Photo | None, int]:
    """올릴 수 있는지 다시 확인하고 사진 줄을 넣어요. 커밋은 부른 쪽에서 해요.

    같은 사진이 먼저 들어와 있으면 넣지 않고 그 사진을 돌려줘요. 방 줄을 잠가서 방 나가기, 제출,
    다른 사진 올리기와 차례로 처리해요. 잠금은 DB에 기록하는 동안만 걸어요.
    """
    room_id, user_id, client_photo_id = photo.room_id, photo.user_id, photo.client_photo_id
    existing, my_count = _check_can_upload(session, room_id, user_id, client_photo_id, settings, lock=True)
    if existing is not None:
        return existing, my_count
    session.add(photo)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        existing = _find_photo(session, room_id, user_id, client_photo_id)
        if existing is None:
            raise
        return existing, my_count
    return None, my_count


def _surely_not_saved(session: Session, photo_id: str) -> bool:
    """커밋 답을 못 받았을 때 사진 줄이 정말 없는지 봐요. 확인할 수 없으면 False라서 파일을 남겨요.

    저장된 사진의 파일을 지우면 그 방의 분석이 실패해서, 모를 때는 남는 파일 쪽을 골라요.
    """
    try:
        return session.get(Photo, photo_id) is None
    except SQLAlchemyError:
        session.rollback()
        logger.warning("사진 %s가 저장됐는지 확인하지 못해 파일을 남겨 뒀어요.", photo_id)
        return False


def _remove_files(storage: PhotoStorage, paths: list[str]) -> None:
    try:
        storage.delete_many(paths)
    except StorageError:
        # 남은 파일은 DB에 없는 파일이라 앱에서 보이지 않아요.
        logger.warning("DB에 저장하지 못한 사진 파일을 지우지 못했어요: %s", ", ".join(paths))


def _prewarm_worker(background_tasks: BackgroundTasks, settings: Settings) -> None:
    """곧 잇기 분석이 올 것 같을 때 꺼진 워커를 미리 켜요(KAN-101).

    워커는 켜지면서 잇기 모델을 불러와요. 사진을 올리기 시작할 때와 첫 사람이 제출할 때 켜 두면
    마지막 사람이 제출할 즈음 모델이 준비돼 있어요. 마지막 사람이 방을 열 때는 rooms.py read_room이 켜요(KAN-142).
    1대만 켜고, 할 일이 없으면 워커가 WORKER_IDLE_EXIT_SECONDS 뒤 스스로 꺼져요.
    """
    if settings.analysis_runner == "worker":
        background_tasks.add_task(prewarm_worker)


def _schedule_analysis(
    background_tasks: BackgroundTasks, make_session: sessionmaker[Session], job_id: str, settings: Settings
) -> None:
    """작업은 이미 jobs에 queued로 들어가 있어요. worker 모드면 분석 워커가 가져가요(KAN-43).

    worker 모드는 응답 뒤 꺼져 있는 워커를 켜요(KAN-47, 설정이 없으면 아무것도 안 함).
    inline 모드(로컬 개발, 테스트 기본값)는 응답을 보낸 뒤 이 프로세스에서 바로 돌려요.
    """
    if settings.analysis_runner == "inline":
        background_tasks.add_task(run_fake_analysis, make_session, job_id, settings.target_year)
    else:
        background_tasks.add_task(wake_worker)


@router.post("/rooms/{room_id}/submit", response_model=RoomResponse)
def submit_photos(
    room_id: uuid.UUID,
    body: SubmitRequest,
    background_tasks: BackgroundTasks,
    user: CurrentUserDep,
    session: SessionDep,
    settings: SettingsDep,
    make_session: SessionMakerDep,
    storage: StorageDep,
) -> RoomResponse:
    """고른 사진을 제출해요. 마지막 사람이 제출하면 분석 작업을 하나 만들고 방이 analyzing이 돼요."""
    # 방 줄을 잠가서 같은 방의 제출을 한 번에 하나씩 처리해요.
    # 잠그지 않으면 두 사람이 동시에 제출할 때 서로의 제출을 못 보고 둘 다 "아직 한 명 남았다"고 판단할 수 있어요.
    room = _require_member_room(session, str(room_id), user.id, lock=True)
    ensure_partner_present(session, room.id, user.id)
    if body.consent is not True:
        raise _error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "analysis_consent_required",
            "사진 분석에 동의해야 제출할 수 있어요.",
        )
    requested = body.photo_ids

    wanted = _normalize_ids(requested)

    if session.get(Submission, (room.id, user.id)) is not None:
        # 네트워크 오류 뒤 같은 요청을 다시 보낸 경우는 처음 결과를 그대로 돌려줘요(순서는 상관없어요).
        if (
            wanted is not None
            and len(wanted) == len(requested)
            and wanted == _submitted_photo_ids(session, room.id, user.id)
        ):
            return _build_room(session, room, user.id)
        raise _already_submitted()
    if room.status != "awaiting_submission":
        raise _invalid_room_state()

    if not 1 <= len(requested) <= settings.photo_limit:
        raise _photo_count_out_of_range(settings.photo_limit)
    if wanted is None:
        raise _invalid_photo()
    if len(wanted) != len(requested):
        raise _invalid_photo("같은 사진이 두 번 들어 있어요.")
    mine = set(
        session.scalars(
            select(Photo.id).where(Photo.id.in_(wanted), Photo.room_id == room.id, Photo.user_id == user.id)
        )
    )
    if mine != wanted:
        raise _invalid_photo()

    # 동의 기록은 지우지 않고 쌓아요. 다시 고르기로 제출 줄이 지워져도 "언제 동의했는지"는 남아요.
    session.add(AnalysisConsent(room_id=room.id, user_id=user.id, round=room.round))
    session.add(Submission(room_id=room.id, user_id=user.id, round=room.round))
    session.flush()  # submission_photos가 가리킬 제출 줄을 먼저 넣어요.
    session.add_all(SubmissionPhoto(room_id=room.id, user_id=user.id, photo_id=photo_id) for photo_id in wanted)
    session.flush()
    try:
        demo_reviewer.submit_copies(session, storage, room, user.id, wanted)  # 심사 계정만(KAN-85)
    except StorageError as exc:
        raise _error(status.HTTP_503_SERVICE_UNAVAILABLE, "storage_unavailable", str(exc)) from exc

    new_job_id = None
    member_count = session.scalar(select(func.count()).select_from(RoomMember).where(RoomMember.room_id == room.id))
    submitted_count = session.scalar(select(func.count()).select_from(Submission).where(Submission.room_id == room.id))
    if member_count == room.capacity and submitted_count == member_count:
        new_job_id = str(uuid.uuid4())
        session.add(Job(id=new_job_id, room_id=room.id, round=room.round, kind="linking", status="queued"))
        session.flush()
        room.status = "analyzing"
        room.job_id = new_job_id

    # 커밋되면 방의 다른 사람에게 "친구가 사진을 골랐어요" 푸시(KAN-48)
    member_ids = session.scalars(select(RoomMember.user_id).where(RoomMember.room_id == room.id))
    others = [uid for uid in member_ids if uid != user.id]
    me = session.get(Profile, user.id)
    notify_after_commit(
        session, others, friend_submitted(room.id, me.nickname if me else None, analysis_started=new_job_id is not None)
    )
    session.commit()
    if new_job_id is not None:
        # 앱은 analyzing 응답을 먼저 받고 GET /jobs/{job_id}로 진행을 봐요.
        _schedule_analysis(background_tasks, make_session, new_job_id, settings)
    else:
        # 먼저 제출한 사람이 있으면 워커를 미리 켜서 모델을 불러 둬요(KAN-101).
        _prewarm_worker(background_tasks, settings)
    return _build_room(session, room, user.id)


# --- 다시 시도와 다시 고르기 (KAN-41) ---


@router.post("/rooms/{room_id}/analysis/retry", response_model=RoomResponse)
def retry_analysis(
    room_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    user: CurrentUserDep,
    session: SessionDep,
    settings: SettingsDep,
    make_session: SessionMakerDep,
) -> RoomResponse:
    """분석이 실패한 방에서 같은 사진으로 새 분석 작업을 만들어요. 방은 analyzing, 응답에 새 job_id.

    분석이 너무 오래 멈춰 있던 방도 먼저 analysis_failed로 바꾼 뒤 새 작업을 만들어요.
    """
    room = _require_member_room(session, str(room_id), user.id, lock=True)
    ensure_partner_present(session, room.id, user.id)
    expire_stale_analysis(
        session, room, settings.analysis_timeout_seconds, settings.analysis_queue_timeout_seconds, notify=False
    )
    if room.status == "analyzing":
        # 두 사람이 거의 동시에 누르거나 네트워크 오류 뒤 다시 보낸 경우. 이미 돌고 있는 작업을 그대로 돌려줘요.
        return _build_room(session, room, user.id)
    if room.status != "analysis_failed":
        raise _invalid_room_state()

    new_job_id = str(uuid.uuid4())
    session.add(Job(id=new_job_id, room_id=room.id, round=room.round, kind="linking", status="queued"))
    session.flush()
    room.status = "analyzing"
    room.job_id = new_job_id
    session.commit()
    _schedule_analysis(background_tasks, make_session, new_job_id, settings)
    return _build_room(session, room, user.id)


@router.post("/rooms/{room_id}/reselect", response_model=RoomResponse)
def reselect_photos(
    room_id: uuid.UUID, user: CurrentUserDep, session: SessionDep, settings: SettingsDep
) -> RoomResponse:
    """누른 사람만 사진을 다시 골라요. 친구의 제출은 그대로 남고, 방은 awaiting_submission, round가 1 늘어요.

    받는 상태: no_candidates, analysis_failed, 그리고 분석 전 awaiting_submission에서 내가 이미 낸 경우.
    다시 낸 사람이 제출하면 새 사진과 친구의 기존 사진으로 새 분석 작업을 만들어요. 지난 회차 후보와 답은 쓰지 않아요.
    """
    room = _require_member_room(session, str(room_id), user.id, lock=True)
    ensure_partner_present(session, room.id, user.id)
    # 멈춘 분석이면 analysis_failed로
    expire_stale_analysis(
        session, room, settings.analysis_timeout_seconds, settings.analysis_queue_timeout_seconds, notify=False
    )
    mine = session.get(Submission, (room.id, user.id))
    if room.status == "awaiting_submission" and mine is None:
        # 이미 다시 고르는 중이에요(네트워크 오류 뒤 다시 보낸 경우 등). 회차를 또 올리지 않아요.
        return _build_room(session, room, user.id)
    if room.status not in ("no_candidates", "analysis_failed", "awaiting_submission"):
        raise _invalid_room_state()

    # 내 제출 줄만 지워요(submission_photos는 같이 지워져요). 올린 사진과 분석 동의 기록은 남아서,
    # 같은 client_photo_id로 다시 올리면 처음 사진을 그대로 써요.
    session.query(SubmissionPhoto).filter(
        SubmissionPhoto.room_id == room.id, SubmissionPhoto.user_id == user.id
    ).delete(synchronize_session=False)
    session.delete(mine)
    room.round += 1
    room.status = "awaiting_submission"
    room.job_id = None
    session.commit()
    return _build_room(session, room, user.id)
