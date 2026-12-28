"""Government departments, their office tree, officers and location rules.

Kept apart from the user's State/District models (jurisdiction.py), which only
say what a GOVERNMENT login may see in the existing analytics.

Office trees differ per department, so `level` is free text (for TNEB:
region, circle, division, subdivision, section) and the tree itself is data.
Everything imported from a file or created by a script carries `source` and
`verification_status` so nothing unverified is mistaken for an official record.
"""
import secrets
import string
from datetime import date, datetime
from typing import Optional

from sqlalchemy import (
    JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, String, Text, UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

UNVERIFIED = "unverified"
VERIFIED = "verified"


def _rand(prefix: str) -> str:
    alphabet = string.ascii_lowercase + string.digits
    return f"{prefix}_" + "".join(secrets.choice(alphabet) for _ in range(10))


class GovernmentDepartment(Base):
    __tablename__ = "government_departments"

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=lambda: _rand("dept"))
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    parent_id: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("government_departments.id"), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(16), default=UNVERIFIED, nullable=False)
    is_dev_seed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class DepartmentOffice(Base):
    """One node of a department's own office tree (organisational hierarchy)."""

    __tablename__ = "department_offices"
    __table_args__ = (
        Index("ix_department_offices_dept_level", "department_id", "level"),
    )

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=lambda: _rand("off"))
    department_id: Mapped[str] = mapped_column(String(20), ForeignKey("government_departments.id"), nullable=False)
    parent_id: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("department_offices.id"), index=True, nullable=True)
    level: Mapped[str] = mapped_column(String(24), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    name_key: Mapped[str] = mapped_column(String(200), index=True, nullable=False)  # normalised, for matching
    # parent path + own code; codes alone repeat (section "539" exists under many subdivisions)
    path_key: Mapped[str] = mapped_column(String(300), unique=True, nullable=False)
    source: Mapped[str] = mapped_column(String(60), nullable=False, default="manual")
    verification_status: Mapped[str] = mapped_column(String(16), default=UNVERIFIED, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    effective_from: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    effective_to: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    office_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)  # verified addresses only
    # The district this office sits in (state-level offices have none). Lets a district login see only its own district.
    district_id: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("districts.id"), index=True, nullable=True)
    is_dev_seed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    parent: Mapped[Optional["DepartmentOffice"]] = relationship(remote_side="DepartmentOffice.id")


class Place(Base):
    """A named place from the government lists (town panchayat, panchayat village)."""

    __tablename__ = "places"
    __table_args__ = (UniqueConstraint("kind", "code", name="uq_place_kind_code"),)

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=lambda: _rand("plc"))
    kind: Mapped[str] = mapped_column(String(24), nullable=False)  # town_panchayat | panchayat_village
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    code_type: Mapped[str] = mapped_column(String(16), nullable=False)  # census | lgd
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    name_key: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    block_name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    district_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    district_key: Mapped[Optional[str]] = mapped_column(String(120), index=True, nullable=True)
    district_id: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("districts.id"), nullable=True)
    source: Mapped[str] = mapped_column(String(60), nullable=False, default="tngis_excel")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class OfficeLocationRule(Base):
    """Which office covers a named place. The routing engine reads only these
    rules plus the live name match; an admin verifies or rejects each rule."""

    __tablename__ = "office_location_rules"
    __table_args__ = (
        UniqueConstraint("office_id", "match_key", name="uq_rule_office_key"),
        Index("ix_office_location_rules_key", "department_id", "match_key"),
    )

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=lambda: _rand("rul"))
    department_id: Mapped[str] = mapped_column(String(20), ForeignKey("government_departments.id"), nullable=False)
    office_id: Mapped[str] = mapped_column(String(20), ForeignKey("department_offices.id"), nullable=False)
    place_id: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("places.id"), nullable=True)
    match_key: Mapped[str] = mapped_column(String(200), nullable=False)  # normalised place name
    match_method: Mapped[str] = mapped_column(String(16), nullable=False, default="name")  # name | place_code
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="proposed")  # proposed|verified|rejected
    created_by: Mapped[str] = mapped_column(String(12), nullable=False, default="auto")  # auto | admin
    note: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    verified_by: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("users.id"), nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Officer(Base):
    """A login account (users row, role GOVERNMENT) tied to one office."""

    __tablename__ = "officers"

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=lambda: _rand("ofr"))
    user_id: Mapped[str] = mapped_column(String(20), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    department_id: Mapped[str] = mapped_column(String(20), ForeignKey("government_departments.id"), nullable=False)
    office_id: Mapped[str] = mapped_column(String(20), ForeignKey("department_offices.id"), index=True, nullable=False)
    designation: Mapped[str] = mapped_column(String(120), nullable=False)
    employee_id: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    official_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(16), default=UNVERIFIED, nullable=False)
    effective_from: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    effective_to: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    is_dev_seed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    office: Mapped["DepartmentOffice"] = relationship()


# ---- who may do what, and where ----------------------------------------------------

PERMISSIONS = (
    "VIEW_COMPLAINT", "VIEW_COMPLAINT_DETAILS", "VIEW_CITIZEN_PRIVATE_DATA", "UPDATE_COMPLAINT_STATUS",
    "ACCEPT_COMPLAINT", "ASSIGN_COMPLAINT", "REASSIGN_COMPLAINT", "ESCALATE_COMPLAINT", "ADD_OFFICIAL_REMARK",
    "UPLOAD_RESOLUTION_EVIDENCE", "CLOSE_COMPLAINT", "VIEW_ANALYTICS", "MANAGE_OFFICERS", "MANAGE_EMPLOYEES",
)


class OfficerAccessGrant(Base):
    """One permission an officer holds at one office, covering that office and every office below it.

    A posting is a set of grants for the officer's own office. Delegation and
    temporary additional charge are extra grants with an end date. A transfer
    ends the old grants and starts new ones, so the history stays.
    """

    __tablename__ = "officer_access_grants"
    __table_args__ = (
        Index("ix_officer_access_grants_officer_perm", "officer_id", "permission"),
        Index("ix_officer_access_grants_office", "office_id"),
    )

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=lambda: _rand("gnt"))
    officer_id: Mapped[str] = mapped_column(String(20), ForeignKey("officers.id", ondelete="CASCADE"), nullable=False)
    office_id: Mapped[str] = mapped_column(String(20), ForeignKey("department_offices.id"), nullable=False)
    permission: Mapped[str] = mapped_column(String(40), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="posting")  # posting | delegation | addl_charge (max 16 chars)
    effective_from: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    effective_to: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    granted_by: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("users.id"), nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class DepartmentCategoryRule(Base):
    """Which department handles a problem: its AI category, optionally plus a keyword in the text."""

    __tablename__ = "department_category_rules"

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=lambda: _rand("dcr"))
    department_id: Mapped[str] = mapped_column(String(20), ForeignKey("government_departments.id"), nullable=False)
    category_key: Mapped[str] = mapped_column(String(100), nullable=False)  # problems.ai_category value
    keyword: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)  # lower-case; none = whole category
    priority: Mapped[int] = mapped_column(nullable=False, default=100)  # higher wins
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ComplaintAssignment(Base):
    """Where a citizen problem was sent. One row per problem; the changes are in the history."""

    __tablename__ = "complaint_assignments"
    __table_args__ = (
        Index("ix_complaint_assignments_office_status", "office_id", "status"),
        Index("ix_complaint_assignments_officer", "officer_id"),
    )

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=lambda: _rand("asg"))
    problem_id: Mapped[str] = mapped_column(String(20), ForeignKey("problems.id", ondelete="CASCADE"), unique=True, nullable=False)
    department_id: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("government_departments.id"), nullable=True)
    office_id: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("department_offices.id"), nullable=True)
    officer_id: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("officers.id"), nullable=True)
    # The field staff member (sweeper, lineman, ...) sent to do the work. Cleared when the complaint moves office.
    assigned_employee_id: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("office_employees.id"), index=True, nullable=True)
    # PENDING_DEPARTMENT_REVIEW | PENDING_OFFICE_MAPPING | PENDING_OFFICER_MAPPING | ASSIGNED | ACCEPTED |
    # IN_PROGRESS | REASSIGNED | ESCALATED | RESOLVED | CLOSED
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    # Where the complaint is, even when no office was found yet: drives what district / state logins see.
    district_id: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("districts.id"), index=True, nullable=True)
    method: Mapped[str] = mapped_column(String(24), nullable=False, default="none")  # how the office was found
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    evidence: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)  # what matched, for the audit
    assigned_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    first_response_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    sla_due_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    office: Mapped[Optional["DepartmentOffice"]] = relationship()
    officer: Mapped[Optional["Officer"]] = relationship()


class ComplaintAssignmentHistory(Base):
    """Every change to an assignment, in order: assigned, accepted, remark, escalated, ..."""

    __tablename__ = "complaint_assignment_history"
    __table_args__ = (Index("ix_complaint_assignment_history_problem", "problem_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=lambda: _rand("his"))
    assignment_id: Mapped[str] = mapped_column(String(20), ForeignKey("complaint_assignments.id", ondelete="CASCADE"), nullable=False)
    problem_id: Mapped[str] = mapped_column(String(20), ForeignKey("problems.id", ondelete="CASCADE"), nullable=False)
    event: Mapped[str] = mapped_column(String(24), nullable=False)
    from_office_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    to_office_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    from_officer_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    to_officer_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    from_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    to_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    actor_user_id: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("users.id"), nullable=True)  # none = system
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# Kinds of field staff each department's lowest office can register. Not login accounts: just a roster.
EMPLOYEE_TYPES: dict[str, tuple[str, ...]] = {
    "PANCHAYAT": ("Sweeper", "Water Manager", "Road Cleaner", "Garbage Collector", "Street Light Mechanic", "Drainage Worker",
                  "Health Worker", "Road Contractor", "Office Assistant", "Other"),
    "TOWN_PANCHAYAT": ("Sanitary Inspector", "Sweeper", "Water Manager", "Road Cleaner", "Garbage Collector", "Drainage Worker",
                       "Street Light Mechanic", "Road Contractor", "Office Assistant", "Other"),
    "MUNICIPAL_CORPORATION": ("Sanitary Inspector", "Conservancy Worker", "Road Contractor", "Assistant Engineer",
                              "Street Light Mechanic", "Drainage Worker", "Water Supply Worker", "Malaria Worker",
                              "Office Assistant", "Other"),
    "DISTRICT_ADMIN": ("Revenue Inspector", "Village Administrative Officer", "Office Assistant", "Other"),
    "ELECTRICITY": ("Lineman", "Wireman", "Meter Reader", "Helper", "Junior Engineer", "Billing Clerk", "Office Assistant", "Other"),
}


class OfficeEmployee(Base):
    """A member of staff posted to an office (a sweeper, a lineman, ...). A roster entry, not a login."""

    __tablename__ = "office_employees"
    __table_args__ = (Index("ix_office_employees_office", "office_id", "active"),)

    id: Mapped[str] = mapped_column(String(20), primary_key=True, default=lambda: _rand("emp"))
    office_id: Mapped[str] = mapped_column(String(20), ForeignKey("department_offices.id"), nullable=False)
    department_id: Mapped[str] = mapped_column(String(20), ForeignKey("government_departments.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    employee_type: Mapped[str] = mapped_column(String(40), nullable=False)
    employee_code: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[Optional[str]] = mapped_column(String(20), ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
