"""App Store 심사용 가상 친구 (KAN-85).

심사관은 휴대폰 한 대로 봐요. 잇기는 두 사람이 사진을 내야 결과가 나와서, 심사 계정에만 가상 친구를 붙여요.

    설정(서버 환경 변수, 비어 있으면 꺼져요)
      DEMO_REVIEWER_USER_IDS  심사 계정 user_id(쉼표로 여러 개)
      DEMO_FRIEND_USER_ID     가상 친구 계정 user_id(프로필이 있어야 해요. scripts/seed_review_demo.py가 만들어요)

    심사 계정이 하면 가상 친구가 따라 하는 것
      방 만들기          → 친구가 바로 2번 자리에 들어와요
      사진 제출          → 친구가 같은 사진을 조금 다른 구도로 잘라(촬영 시각 +3분) 같이 제출해요. 그래서 분석이 바로 시작되고 후보가 나와요
                           (똑같은 사진 두 장이면 회고 카드가 '서로 다른 시선'으로 안 보여서 구도를 바꿔요)
      공개 여부 저장      → 친구는 같은 후보를 모두 공개해요
      같은 순간 답       → 친구도 같은 답을 해요
      공유 링크 만들기    → 친구도 동의해요

심사 계정이 아닌 사용자는 아무것도 바뀌지 않아요(tests/test_demo_reviewer.py).
친구 사진 파일은 심사 계정 사진을 잘라 만든 것이라 다른 사람 사진이 섞이지 않아요.
"""

import io
import logging
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AnalysisConsent, Photo, Profile, Room, RoomMember, Submission, SubmissionPhoto
from app.storage import PhotoStorage

logger = logging.getLogger(__name__)

FRIEND_TIME_SHIFT = timedelta(minutes=3)
# 친구 사진은 원본의 78% 크기 창을 오른쪽 아래로 옮겨 잘라, 원래 크기로 다시 키워요. 같은 장소지만 다른 구도로 보여요.
FRIEND_CROP = 0.78
FRIEND_FORMATS = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}


def friend_view(data: bytes, content_type: str) -> bytes:
    """가상 친구용으로 같은 사진을 다른 구도로 바꿔요. 읽을 수 없는 형식이면 원본 그대로예요."""
    image_format = FRIEND_FORMATS.get(content_type)
    if image_format is None:
        return data
    try:
        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(data)) as source:
            image = ImageOps.exif_transpose(source)
            width, height = image.size
            crop_w, crop_h = int(width * FRIEND_CROP), int(height * FRIEND_CROP)
            left, top = width - crop_w, int((height - crop_h) * 0.6)
            view = image.crop((left, top, left + crop_w, top + crop_h)).resize((width, height), Image.LANCZOS)
            if image_format == "JPEG" and view.mode not in ("RGB", "L"):
                view = view.convert("RGB")
            out = io.BytesIO()
            view.save(out, format=image_format, **({"quality": 90} if image_format != "PNG" else {}))
            return out.getvalue()
    except Exception:  # noqa: BLE001 - 데모 사진이 안 바뀌어도 흐름은 이어져야 해요.
        logger.warning("심사용 가상 친구 사진의 구도를 바꾸지 못해 원본을 써요", exc_info=True)
        return data


def demo_friend_for(session: Session, user_id: str) -> str | None:
    """user_id가 심사 계정이면 가상 친구 user_id, 아니면 None."""
    settings = get_settings()
    friend = (settings.demo_friend_user_id or "").strip()
    reviewers = {item.strip() for item in (settings.demo_reviewer_user_ids or "").split(",") if item.strip()}
    if not friend or user_id not in reviewers or user_id == friend:
        return None
    if session.get(Profile, friend) is None:
        logger.warning("심사용 가상 친구 프로필이 없어요. scripts/seed_review_demo.py를 실행해 주세요.")
        return None
    return friend


def friend_in_room(session: Session, room: Room, user_id: str) -> str | None:
    """심사 계정의 방에 가상 친구가 들어 있으면 친구 user_id."""
    friend = demo_friend_for(session, user_id)
    if friend is None or session.get(RoomMember, (room.id, friend)) is None:
        return None
    return friend


def join_new_room(session: Session, room: Room, user_id: str, seat: int) -> None:
    """방 만들기 바로 뒤에 불러요. 커밋은 부른 쪽에서 해요."""
    friend = demo_friend_for(session, user_id)
    if friend is not None:
        session.add(RoomMember(room_id=room.id, user_id=friend, seat=seat))


def submit_copies(session: Session, storage: PhotoStorage, room: Room, user_id: str, photo_ids: set[str]) -> None:
    """심사 계정이 사진을 제출할 때, 가상 친구도 같은 사진을 복사해 제출해요. 커밋은 부른 쪽에서 해요."""
    friend = friend_in_room(session, room, user_id)
    if friend is None or session.get(Submission, (room.id, friend)) is not None:
        return
    copies: list[str] = []
    for photo in session.scalars(select(Photo).where(Photo.id.in_(photo_ids))):
        copy_id = str(uuid.uuid4())
        extension = photo.storage_path.rsplit(".", 1)[-1]
        path = f"{room.id}/{friend}/{copy_id}.{extension}"
        data = friend_view(storage.download(photo.storage_path), photo.content_type)
        storage.upload(path, data, photo.content_type)
        session.add(
            Photo(
                id=copy_id,
                room_id=room.id,
                user_id=friend,
                client_photo_id=f"demo-{photo.id}",
                storage_path=path,
                content_type=photo.content_type,
                size_bytes=len(data),
                captured_at=photo.captured_at + FRIEND_TIME_SHIFT if photo.captured_at else None,
            )
        )
        copies.append(copy_id)
    session.add(AnalysisConsent(room_id=room.id, user_id=friend, round=room.round))
    session.add(Submission(room_id=room.id, user_id=friend, round=room.round))
    session.flush()
    session.add_all(SubmissionPhoto(room_id=room.id, user_id=friend, photo_id=copy_id) for copy_id in copies)
    session.flush()
    logger.info("심사용 가상 친구가 방 %s에 사진 %d장을 냈어요", room.id, len(copies))


def mirror_answers(session: Session, room: Room, user_id: str, states: list, field: str, value_for) -> None:
    """심사 계정이 답한 뒤 가상 친구의 답을 채워요. value_for(내 답) → 친구 답. states는 candidates의 CandidateState."""
    friend = friend_in_room(session, room, user_id)
    if friend is None:
        return
    for state in states:
        mine, theirs = state.responses.get(user_id), state.responses.get(friend)
        if mine is None or theirs is None:
            continue
        value = value_for(getattr(mine, field))
        if value is not None and getattr(theirs, field) == "pending":
            setattr(theirs, field, value)
