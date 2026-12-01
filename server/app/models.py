"""DB 테이블 모양.

실제 Supabase에는 migrations/ 폴더의 SQL 파일(0001, 0002, ...)로 같은 테이블을 만들어요.
이 파일을 바꾸면 SQL 파일도 같이 바꿔야 해요.

- profiles: 사용자 한 명당 한 줄. 닉네임을 저장해요.
- consents: 동의할 때마다 한 줄씩 쌓여요(지우거나 고치지 않음).
  같은 종류는 가장 나중에 쌓인 줄(id가 가장 큰 줄)이 지금 상태예요. "언제 무엇에 동의했는지" 기록이 남아요.
- rooms: 방 하나당 한 줄. 초대 코드와 방 상태를 저장해요.
- rooms: 정원(capacity)도 방마다 저장해요. 기본은 설정값 ROOM_CAPACITY(첫 베타는 2명)예요.
- room_members: 방에 들어간 사람 한 명당 한 줄. 자리 번호(seat)는 1(만든 사람), 2, 3...(들어온 순서)이에요.
  (방, 자리 번호)가 겹치지 않게 막아서, 두 사람이 동시에 같은 자리에 앉으려 해도 한 명만 들어가요.

user_id는 Supabase Auth가 정한 사용자 ID(토큰의 sub)예요.
"""

from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

NICKNAME_MAX_LENGTH = 20
CONSENT_TYPES = ("terms", "privacy", "push")


def utc_now() -> datetime:
    return datetime.now(UTC)


class Profile(Base):
    __tablename__ = "profiles"

    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    nickname: Mapped[str | None] = mapped_column(String(NICKNAME_MAX_LENGTH))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class Consent(Base):
    __tablename__ = "consents"
    __table_args__ = (
        CheckConstraint("type IN ('terms', 'privacy', 'push')", name="consents_type_check"),
        Index("consents_user_type_idx", "user_id", "type", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(20))
    policy_version: Mapped[str] = mapped_column(String(40))
    agreed: Mapped[bool] = mapped_column(Boolean)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


INVITE_CODE_LENGTH = 8


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (
        CheckConstraint("status IN ('awaiting_submission')", name="rooms_status_check"),
        CheckConstraint("capacity >= 2", name="rooms_capacity_check"),
    )

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True)
    # 하이픈 없이 대문자 8자로 저장해요. 화면에는 "K7Q2-MX9P"처럼 4자씩 나눠 보여 줘요.
    invite_code: Mapped[str] = mapped_column(String(INVITE_CODE_LENGTH), unique=True)
    created_by: Mapped[str] = mapped_column(Uuid(as_uuid=False), ForeignKey("profiles.user_id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(30), default="awaiting_submission")
    capacity: Mapped[int] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class RoomMember(Base):
    __tablename__ = "room_members"
    __table_args__ = (
        CheckConstraint("seat >= 1", name="room_members_seat_check"),
        UniqueConstraint("room_id", "seat", name="room_members_room_seat_key"),
        Index("room_members_user_idx", "user_id"),
    )

    room_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False),
        ForeignKey("rooms.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False),
        ForeignKey("profiles.user_id", ondelete="CASCADE"),
        primary_key=True,
    )
    seat: Mapped[int] = mapped_column(SmallInteger)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
