import secrets
import string
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _rand(prefix: str) -> str:
    alphabet = string.ascii_lowercase + string.digits
    return f"{prefix}_" + "".join(secrets.choice(alphabet) for _ in range(10))


class StateUT(Base):
    """Master table of Indian States (28) and Union Territories (8)."""

    __tablename__ = "states_uts"

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=lambda: _rand("st"))
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)  # state | ut
    district_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    districts: Mapped[list["District"]] = relationship(back_populates="state", cascade="all, delete-orphan")


class District(Base):
    """Master table of Indian Districts linked to their parent State/UT."""

    __tablename__ = "districts"
    __table_args__ = (UniqueConstraint("state_id", "code", name="uq_district_state_code"),)

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=lambda: _rand("dst"))
    state_id: Mapped[str] = mapped_column(String(20), ForeignKey("states_uts.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    number_in_state: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    state: Mapped["StateUT"] = relationship(back_populates="districts")


class GovernmentJurisdiction(Base):
    """Maps a GOVERNMENT user account to its India / State / District jurisdiction."""

    __tablename__ = "government_jurisdictions"

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=lambda: _rand("jur"))
    user_id: Mapped[str] = mapped_column(String(20), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    level: Mapped[str] = mapped_column(String(16), index=True, nullable=False)  # india | state | district
    state_id: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("states_uts.id", ondelete="SET NULL"), index=True, nullable=True)
    district_id: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("districts.id", ondelete="SET NULL"), index=True, nullable=True)
    designation: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
