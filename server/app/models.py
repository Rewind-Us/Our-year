"""DB 테이블 모양.

실제 Supabase에는 migrations/0001_profiles_consents.sql로 같은 테이블을 만들어요.
이 파일을 바꾸면 SQL 파일도 같이 바꿔야 해요.

- profiles: 사용자 한 명당 한 줄. 닉네임을 저장해요.
- consents: 동의할 때마다 한 줄씩 쌓여요(지우거나 고치지 않음).
  같은 종류는 가장 나중에 쌓인 줄(id가 가장 큰 줄)이 지금 상태예요. "언제 무엇에 동의했는지" 기록이 남아요.

user_id는 Supabase Auth가 정한 사용자 ID(토큰의 sub)예요.
"""

from datetime import UTC, datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, String, Uuid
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
