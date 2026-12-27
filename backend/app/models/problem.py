import secrets
import string
from datetime import datetime
from typing import Optional

from sqlalchemy import Enum as SAEnum
from sqlalchemy import CheckConstraint, DateTime, String, func, ForeignKey, Text, JSON, Float
from sqlalchemy.orm import Mapped, mapped_column, relationship

try:
    from pgvector.sqlalchemy import Vector
except ImportError:
    Vector = None

from app.core.database import Base
from app.models.enums import RoleEnum, ProblemStatusEnum, ProblemPriorityEnum, SolutionStatusEnum
from app.models.team import Team


def generate_problem_id() -> str:
    """Generate a human-readable problem ID."""
    alphabet = string.ascii_lowercase + string.digits
    random_part = ''.join(secrets.choice(alphabet) for _ in range(10))
    return f"prob_{random_part}"


def generate_solution_id() -> str:
    """Generate a human-readable solution ID."""
    alphabet = string.ascii_lowercase + string.digits
    random_part = ''.join(secrets.choice(alphabet) for _ in range(10))
    return f"sol_{random_part}"


class Problem(Base):
    """PROBLEMS table — Phase 2."""

    __tablename__ = "problems"
    __table_args__ = (
        CheckConstraint("source IN ('citizen', 'government')", name="ck_problems_source"),
        CheckConstraint(
            "route IN ('innovation', 'government_only', 'needs_review')", name="ck_problems_route"
        ),
        CheckConstraint("audience IN ('students', 'industry', 'both')", name="ck_problems_audience"),
        CheckConstraint("route_set_by IN ('ai', 'manual')", name="ck_problems_route_set_by"),
    )

    id: Mapped[str] = mapped_column(
        String(20), primary_key=True, default=generate_problem_id
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_urls: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)  # Evidence files/recordings
    evidence_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # Transcribed voice/text evidence
    
    # Location for map feature
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    address: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    
    # Tags and categorization
    tags: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)  # User-provided tags
    ai_tags: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)  # AI-generated tags
    ai_category: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)  # AI categorization
    ai_priority: Mapped[Optional[ProblemPriorityEnum]] = mapped_column(
        SAEnum(ProblemPriorityEnum, name="priority_enum", native_enum=True), nullable=True
    )
    ai_duplicate_check: Mapped[Optional[bool]] = mapped_column(nullable=True, default=False)
    ai_duplicate_of: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # ID of duplicate problem

    # pgvector embedding for semantic duplicate detection (plan.txt §8.4)
    embedding = None  # Set below if pgvector is available
    
    # Status and workflow
    status: Mapped[ProblemStatusEnum] = mapped_column(
        SAEnum(ProblemStatusEnum, name="problem_status_enum", native_enum=True),
        default=ProblemStatusEnum.PENDING_VALIDATION,
        nullable=False
    )
    
    # Audience routing. `source` is who posted it; `route` applies to citizen
    # problems and `audience` to government posts. Values: ProblemSourceEnum,
    # ProblemRouteEnum, ProblemAudienceEnum.
    source: Mapped[str] = mapped_column(
        String(20), default="citizen", server_default="citizen", nullable=False
    )
    route: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    audience: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    route_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    route_set_by: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # ai | manual
    route_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Assigned solver (HEI team, industry, etc.)
    assigned_to_id: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("users.id"), nullable=True)
    assigned_to: Mapped[Optional["User"]] = relationship(foreign_keys=[assigned_to_id])
    
    # Submitter
    submitter_id: Mapped[str] = mapped_column(String(20), ForeignKey("users.id"), nullable=False)
    submitter: Mapped["User"] = relationship(foreign_keys=[submitter_id], back_populates="problems_submitted")
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )

    # Soft-delete (uploader or admin can remove a problem; reason is recorded)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    deletion_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    deleted_by_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)

    # Relationships
    solutions: Mapped[list["Solution"]] = relationship(back_populates="problem", cascade="all, delete-orphan")
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="problem", cascade="all, delete-orphan")
    problem_tags: Mapped[list["ProblemTag"]] = relationship(back_populates="problem", cascade="all, delete-orphan")
    routing_logs: Mapped[list["RoutingLog"]] = relationship(back_populates="problem", cascade="all, delete-orphan")


# Add pgvector embedding column if available
if Vector is not None:
    Problem.embedding = mapped_column(Vector(384), nullable=True)  # 384-dim for small models


class Solution(Base):
    """SOLUTIONS table — Phase 2."""

    __tablename__ = "solutions"

    id: Mapped[str] = mapped_column(
        String(20), primary_key=True, default=generate_solution_id
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    
    # Solution details
    approach: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tech_stack: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    estimated_timeline: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    estimated_budget: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    # Status
    status: Mapped[SolutionStatusEnum] = mapped_column(
        SAEnum(SolutionStatusEnum, name="solution_status_enum", native_enum=True),
        default=SolutionStatusEnum.DRAFT,
        nullable=False
    )

    # Review & forwarding trail (Phase 4/5)
    approved_by: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    forwarded_to_industry_id: Mapped[Optional[str]] = mapped_column(
        String(20), ForeignKey("industries.id"), nullable=True
    )
    forwarded_by: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("users.id"), nullable=True)
    forwarded_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Links
    github_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    demo_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    document_urls: Mapped[Optional[list[str]]] = mapped_column(JSON, nullable=True)
    
    # Problem reference
    problem_id: Mapped[str] = mapped_column(String(20), ForeignKey("problems.id"), nullable=False)
    problem: Mapped["Problem"] = relationship(back_populates="solutions")

    # University team that authored this proposal (Phase 4)
    team_id: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("teams.id"), nullable=True)
    team: Mapped[Optional["Team"]] = relationship(back_populates="proposals")
    
    # Author (solver)
    author_id: Mapped[str] = mapped_column(String(20), ForeignKey("users.id"), nullable=False)
    author: Mapped["User"] = relationship(foreign_keys=[author_id], back_populates="solutions")
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )