import secrets
import string
from datetime import datetime
from typing import Optional

from sqlalchemy import String, Boolean, DateTime, Float, JSON, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import RoleEnum


def _rand(prefix: str) -> str:
    alphabet = string.ascii_lowercase + string.digits
    return f"{prefix}_" + "".join(secrets.choice(alphabet) for _ in range(10))


class University(Base):
    """UNIVERSITIES table — Phase 4 (org record for HEIs)."""

    __tablename__ = "universities"

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=lambda: _rand("uni"))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    registration_no: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    district: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    state: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Where the row came from and how far a college head has been checked (see services/institution_verify.py).
    source: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # dce | hipo | aishe | aicte | manual
    aishe_code: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    institution_type: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    website: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    domains: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)  # official e-mail domains
    # unclaimed | pending_review | verified | rejected | legacy (created before the registry existed)
    verification_status: Mapped[str] = mapped_column(String(20), default="unclaimed", nullable=False)
    head_user_id: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("users.id"), nullable=True)
    # The university a college is affiliated to (for example Anna University).
    parent_id: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("universities.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    members: Mapped[list["UniversityMember"]] = relationship(back_populates="university", cascade="all, delete-orphan")
    departments: Mapped[list["UniversityDepartment"]] = relationship(back_populates="university", cascade="all, delete-orphan")


class UniversityDepartment(Base):
    """A department of a college with the research areas it works in. Used to match problems to colleges."""

    __tablename__ = "university_departments"

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=lambda: _rand("dep"))
    university_id: Mapped[str] = mapped_column(String(20), ForeignKey("universities.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    research_areas: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)

    university: Mapped["University"] = relationship(back_populates="departments")


class UniversityMember(Base):
    """UNIVERSITY_MEMBERS table — links a User (student/faculty) to a University."""

    __tablename__ = "university_members"

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=lambda: _rand("umem"))
    university_id: Mapped[str] = mapped_column(String(20), ForeignKey("universities.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(String(20), ForeignKey("users.id"), nullable=False)
    member_role: Mapped[str] = mapped_column(String(20), default="student", nullable=False)  # student|faculty_mentor|admin
    department: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)  # student's department
    roll_number: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # student's roll number
    expertise: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)  # a faculty member's specialisations
    added_by: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # user id of the head/faculty who created the account
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    university: Mapped["University"] = relationship(back_populates="members")


class Industry(Base):
    """INDUSTRIES table — Phase 5 (org record for companies/startups)."""

    __tablename__ = "industries"

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=lambda: _rand("ind"))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    type: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)  # startup|msme|corporate|csr|research_institution|innovation_hub
    registration_no: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    district: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    state: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    domain_tags: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("users.id"), nullable=True)  # owning industry account
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    collaborations: Mapped[list["Collaboration"]] = relationship(back_populates="industry", cascade="all, delete-orphan")
