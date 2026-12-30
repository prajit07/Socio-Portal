from datetime import datetime
from typing import Optional, List

from pydantic import BaseModel, ConfigDict, field_validator


class UniversityCreate(BaseModel):
    name: str
    registration_no: Optional[str] = None
    address: Optional[str] = None
    district: Optional[str] = None
    state: Optional[str] = None


class UniversityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    registration_no: Optional[str] = None
    address: Optional[str] = None
    district: Optional[str] = None
    state: Optional[str] = None
    verified: bool
    institution_type: Optional[str] = None
    website: Optional[str] = None
    verification_status: str = "unclaimed"
    domains: Optional[List[str]] = None
    created_at: datetime


class UniversityMemberCreate(BaseModel):
    user_id: str
    member_role: str = "student"  # student|faculty_mentor|admin
    department: Optional[str] = None
    roll_number: Optional[str] = None


class StudentBulkItem(BaseModel):
    name: str
    email: str
    department: str
    roll_number: str
    password: Optional[str] = None


class StudentBulkAdd(BaseModel):
    students: List[StudentBulkItem]


class UniversitySuggest(BaseModel):
    name: str
    state: Optional[str] = None


class IndustryCreate(BaseModel):
    name: str
    type: Optional[str] = None
    registration_no: Optional[str] = None
    address: Optional[str] = None
    district: Optional[str] = None
    state: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    domain_tags: Optional[List[str]] = None

    @field_validator("domain_tags")
    @classmethod
    def _tidy_tags(cls, v):
        return clean_domain_tags(v)


def clean_domain_tags(tags):
    """Trim, drop blanks and repeats (ignoring case), keep at most 20 of at most 60 characters each."""
    if tags is None:
        return None
    seen, out = set(), []
    for t in tags:
        t = " ".join(str(t).split())[:60]
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out[:20]


class IndustryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    type: Optional[str] = None
    registration_no: Optional[str] = None
    address: Optional[str] = None
    district: Optional[str] = None
    state: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    domain_tags: Optional[List[str]] = None
    verified: bool
    created_at: datetime


class FacultyCreate(BaseModel):
    name: str
    email: str
    department: str
    phone: Optional[str] = None


class StudentCreate(BaseModel):
    name: str
    email: str
    department: str
    roll_number: str
    phone: Optional[str] = None
