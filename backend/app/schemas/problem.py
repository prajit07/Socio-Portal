from datetime import datetime
from typing import Optional, List, Union

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.enums import (
    ProblemAudienceEnum,
    ProblemRouteEnum,
    ProblemSourceEnum,
    RoleEnum,
    ProblemStatusEnum,
    ProblemPriorityEnum,
    SolutionStatusEnum,
)


# ==================== Problem Schemas ====================

class SubmitterOut(BaseModel):
    """Minimal public identity of a problem's submitter.

    Intentionally role-gated: problem endpoints only populate this for
    GOVERNMENT / ADMIN viewers; other roles receive null, keeping reporters
    anonymous to the general public.
    """
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    role: RoleEnum

class ProblemBase(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    evidence_urls: Optional[List[str]] = None
    evidence_text: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    address: Optional[str] = None
    tags: Optional[List[str]] = None


class ProblemCreate(ProblemBase):
    # Government posts only; "both" when left out.
    audience: Optional[ProblemAudienceEnum] = None


class ProblemRouteUpdate(BaseModel):
    """`route` for a citizen problem, `audience` for a government post."""
    route: Optional[ProblemRouteEnum] = None
    audience: Optional[ProblemAudienceEnum] = None


class ProblemStatsOut(BaseModel):
    """Public totals. Must never contain anything about a single problem."""
    total_problems: int
    resolved_problems: int
    teams: int
    universities: int
    industries: int


class ProblemUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, min_length=1)
    evidence_urls: Optional[List[str]] = None
    evidence_text: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    address: Optional[str] = None
    tags: Optional[List[str]] = None
    status: Optional[ProblemStatusEnum] = None
    ai_tags: Optional[List[str]] = None
    ai_category: Optional[str] = None
    ai_priority: Optional[ProblemPriorityEnum] = None
    ai_duplicate_check: Optional[bool] = None
    ai_duplicate_of: Optional[str] = None
    assigned_to_id: Optional[str] = None


class ProblemOut(ProblemBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    status: ProblemStatusEnum
    source: ProblemSourceEnum
    route: Optional[ProblemRouteEnum] = None
    audience: Optional[ProblemAudienceEnum] = None
    # Populated only for GOVERNMENT/ADMIN.
    route_confidence: Optional[float] = None
    route_set_by: Optional[str] = None
    ai_tags: Optional[List[str]] = None
    ai_category: Optional[str] = None
    ai_priority: Optional[ProblemPriorityEnum] = None
    ai_duplicate_check: Optional[bool] = None
    ai_duplicate_of: Optional[str] = None
    assigned_to_id: Optional[str] = None
    submitter_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None
    deletion_reason: Optional[str] = None
    team_count: int = 0
    # Statuses this viewer may move the problem to. Empty for most people.
    allowed_statuses: List[ProblemStatusEnum] = []
    # Populated only for GOVERNMENT/ADMIN (the submitter sees their own id).
    submitter: Optional[SubmitterOut] = None


class ProblemListOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    description: str
    status: ProblemStatusEnum
    source: ProblemSourceEnum
    route: Optional[ProblemRouteEnum] = None
    audience: Optional[ProblemAudienceEnum] = None
    ai_category: Optional[str] = None
    ai_priority: Optional[ProblemPriorityEnum] = None
    ai_tags: Optional[List[str]] = None
    submitter_id: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    address: Optional[str] = None
    tags: Optional[List[str]] = None
    created_at: datetime
    deleted_at: Optional[datetime] = None
    team_count: int = 0


class ProblemProgressOut(BaseModel):
    team_count: int
    # Fields depend on the viewer; see services/team_progress.py.
    teams: List[dict]


class ProblemDelete(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


# ==================== Solution Schemas ====================

class SolutionBase(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    approach: Optional[str] = None
    tech_stack: Optional[List[str]] = None
    estimated_timeline: Optional[str] = None
    estimated_budget: Optional[Union[str, int, float]] = None
    github_url: Optional[str] = None
    demo_url: Optional[str] = None
    document_urls: Optional[List[str]] = None

    @field_validator("estimated_budget", mode="before")
    @classmethod
    def coerce_budget(cls, v):
        if v is None or isinstance(v, str):
            return v
        return str(int(v)) if isinstance(v, bool) is False and float(v).is_integer() else str(v)


class SolutionCreate(SolutionBase):
    pass


class SolutionUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, min_length=1)
    approach: Optional[str] = None
    tech_stack: Optional[List[str]] = None
    estimated_timeline: Optional[str] = None
    estimated_budget: Optional[Union[str, int, float]] = None
    github_url: Optional[str] = None
    demo_url: Optional[str] = None
    document_urls: Optional[List[str]] = None
    status: Optional[SolutionStatusEnum] = None


class SolutionOut(SolutionBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    status: SolutionStatusEnum
    problem_id: str
    author_id: Optional[str] = None
    approved_by: Optional[str] = None
    approved_at: Optional[datetime] = None
    forwarded_by: Optional[str] = None
    forwarded_at: Optional[datetime] = None
    forwarded_to_industry_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class SolutionListOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    status: SolutionStatusEnum
    problem_id: str
    author_id: Optional[str] = None
    created_at: datetime


# ==================== User Schemas (Extended) ====================

class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    email: EmailStr
    role: RoleEnum
    phone: Optional[str] = None
    domain_tags: Optional[List[str]] = None


class UserUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    phone: Optional[str] = Field(default=None, max_length=32)
    domain_tags: Optional[List[str]] = None