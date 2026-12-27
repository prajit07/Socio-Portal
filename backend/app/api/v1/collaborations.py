from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, File, UploadFile, Form
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.models.collaboration import Collaboration, Milestone, Deliverable, IPRecord, SocialImpactReport
from app.models.problem import Solution, Problem
from app.models.org import Industry
from app.models.enums import ProblemStatusEnum, NotificationTypeEnum
from app.services.notification_service import create_notification
from app.services.storage_service import save_file
from app.services.visibility import (
    can_edit_solution,
    collaboration_filter,
    get_visible_collaboration,
    get_visible_solution,
    owns_industry,
)
from app.schemas.collaboration import (
    CollaborationCreate,
    CollaborationUpdate,
    CollaborationOut,
    MilestoneCreate,
    MilestoneUpdate,
    MilestoneOut,
    DeliverableIn,
    DeliverableOut,
    IPRecordIn,
    IPRecordOut,
    ImpactReportIn,
    ImpactReportOut,
)

router = APIRouter(prefix="/collaborations", tags=["collaborations"])

STAGE_TO_STATUS = {
    "interested": ProblemStatusEnum.IN_COLLABORATION,
    "funding": ProblemStatusEnum.IN_COLLABORATION,
    "prototype": ProblemStatusEnum.PROTOTYPE,
    "pilot": ProblemStatusEnum.PILOT,
    "implementation": ProblemStatusEnum.IMPLEMENTED,
    "impact_logged": ProblemStatusEnum.CLOSED,
}


def _managed_collaboration(db: Session, user: User, collaboration_id: str) -> Collaboration:
    """The company that owns the collaboration, or an admin."""
    c = get_visible_collaboration(db, user, collaboration_id)
    if not owns_industry(db, user, c.industry_id):
        raise HTTPException(status_code=403, detail="Only the partner company can do this")
    return c


def _working_collaboration(db: Session, user: User, collaboration_id: str) -> Collaboration:
    """The partner company, the proposal's team, or an admin."""
    c = get_visible_collaboration(db, user, collaboration_id)
    if not owns_industry(db, user, c.industry_id):
        proposal = db.get(Solution, c.proposal_id)
        if not can_edit_solution(db, user, proposal):
            raise HTTPException(status_code=403, detail="Only the partner company and the team can do this")
    return c


def _notify(db, user_id, message, ref=None):
    create_notification(db, user_id=user_id, message=message, reference_id=ref)


@router.post("", response_model=CollaborationOut, status_code=status.HTTP_201_CREATED)
def express_interest(
    payload: CollaborationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role.value not in ("industry", "admin"):
        raise HTTPException(status_code=403, detail="Only industry partners can start collaborations")
    proposal = get_visible_solution(db, current_user, payload.proposal_id)
    ind = db.get(Industry, payload.industry_id)
    if not ind:
        raise HTTPException(status_code=404, detail="Industry not found")
    if not owns_industry(db, current_user, ind.id):
        raise HTTPException(status_code=403, detail="You can only collaborate as your own company")
    collab = Collaboration(
        proposal_id=payload.proposal_id,
        industry_id=payload.industry_id,
        stage=payload.stage,
        engagement_type=payload.engagement_type or "express_interest",
        funding_status=payload.funding_status,
        notes=payload.notes,
    )
    db.add(collab)
    db.flush()
    problem = db.get(Problem, proposal.problem_id)
    if problem:
        problem.status = ProblemStatusEnum.IN_COLLABORATION
    action_label = {
        "express_interest": "expressed interest in",
        "fund": "committed funding for",
        "co_develop": "is co-developing",
    }.get(collab.engagement_type, "expressed interest in")
    _notify(db, proposal.author_id, f"Industry '{ind.name}' {action_label} your proposal '{proposal.title}'.", proposal.id)
    db.commit()
    db.refresh(collab)
    return collab


@router.get("", response_model=list[CollaborationOut])
def list_collaborations(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """The collaborations this user may see (rules: services/visibility.py)."""
    return (
        db.query(Collaboration)
        .filter(collaboration_filter(current_user))
        .order_by(Collaboration.started_at.desc())
        .all()
    )


@router.get("/{collaboration_id}", response_model=dict)
def get_collaboration(collaboration_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    c = get_visible_collaboration(db, current_user, collaboration_id)
    return {
        "id": c.id,
        "proposal_id": c.proposal_id,
        "industry_id": c.industry_id,
        "stage": c.stage,
        "engagement_type": c.engagement_type,
        "funding_status": c.funding_status,
        "testing_outcomes": c.testing_outcomes,
        "startup_created": c.startup_created,
        "notes": c.notes,
        "started_at": c.started_at,
        "updated_at": c.updated_at,
        "milestones": [
            {"id": m.id, "title": m.title, "status": m.status, "due_date": m.due_date, "completed_at": m.completed_at, "description": m.description}
            for m in c.milestones
        ],
        "ip_records": [{"id": i.id, "type": i.type, "status": i.status, "reference_no": i.reference_no, "file_url": i.file_url} for i in c.ip_records],
        "impact_reports": [
            {"id": r.id, "beneficiaries_count": r.beneficiaries_count, "impact_summary": r.impact_summary, "district": r.district, "state": r.state}
            for r in c.impact_reports
        ],
    }


@router.patch("/{collaboration_id}", response_model=CollaborationOut)
def update_collaboration(
    collaboration_id: str,
    payload: CollaborationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    c = _managed_collaboration(db, current_user, collaboration_id)
    data = payload.model_dump(exclude_unset=True)
    if data.get("stage"):
        c.stage = data["stage"]
        problem = db.query(Problem).join(Solution, Solution.problem_id == Problem.id).filter(Solution.id == c.proposal_id).first()
        if problem and data["stage"] in STAGE_TO_STATUS:
            problem.status = STAGE_TO_STATUS[data["stage"]]
    if data.get("notes") is not None:
        c.notes = data["notes"]
    # Explicit engagement actions: Fund / Co-Develop (PS 26043 industry module).
    if data.get("engagement_type") is not None:
        c.engagement_type = data["engagement_type"]
    if data.get("funding_status") is not None:
        c.funding_status = data["funding_status"]
    if data.get("testing_outcomes") is not None:
        c.testing_outcomes = data["testing_outcomes"]
    if data.get("startup_created") is not None:
        c.startup_created = bool(data["startup_created"])
    db.commit()
    db.refresh(c)
    return c


@router.post("/{collaboration_id}/milestones", response_model=MilestoneOut, status_code=status.HTTP_201_CREATED)
def add_milestone(collaboration_id: str, payload: MilestoneCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _working_collaboration(db, current_user, collaboration_id)
    m = Milestone(collaboration_id=collaboration_id, **payload.model_dump())
    db.add(m)
    db.commit()
    db.refresh(m)
    return m


@router.patch("/{collaboration_id}/milestones/{milestone_id}", response_model=MilestoneOut)
def update_milestone(collaboration_id: str, milestone_id: str, payload: MilestoneUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _working_collaboration(db, current_user, collaboration_id)
    m = db.get(Milestone, milestone_id)
    if not m or m.collaboration_id != collaboration_id:
        raise HTTPException(status_code=404, detail="Milestone not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(m, k, v)
    db.commit()
    db.refresh(m)
    return m


@router.post("/{collaboration_id}/deliverables", response_model=DeliverableOut, status_code=status.HTTP_201_CREATED)
def add_deliverable(collaboration_id: str, milestone_id: str, payload: DeliverableIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _working_collaboration(db, current_user, collaboration_id)
    m = db.get(Milestone, milestone_id)
    if not m or m.collaboration_id != collaboration_id:
        raise HTTPException(status_code=404, detail="Milestone not found")
    d = Deliverable(milestone_id=milestone_id, **payload.model_dump())
    db.add(d)
    db.commit()
    db.refresh(d)
    return d


@router.post("/{collaboration_id}/ip", response_model=IPRecordOut, status_code=status.HTTP_201_CREATED)
def add_ip(collaboration_id: str, payload: IPRecordIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _working_collaboration(db, current_user, collaboration_id)
    ip = IPRecord(collaboration_id=collaboration_id, **payload.model_dump())
    db.add(ip)
    db.commit()
    db.refresh(ip)
    return ip


@router.post("/{collaboration_id}/ip/upload", response_model=IPRecordOut, status_code=status.HTTP_201_CREATED)
def upload_ip_document(
    collaboration_id: str,
    file: UploadFile = File(...),
    type: str = Form("patent"),
    status: str = Form("filed"),
    reference_no: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Attach an actual IP document (patent/copyright application) to the record."""
    _working_collaboration(db, current_user, collaboration_id)
    content = file.file.read()
    file_url = save_file(content, file.filename or "ip-document.pdf")
    ip = IPRecord(
        collaboration_id=collaboration_id,
        type=type,
        status=status,
        reference_no=reference_no,
        file_url=file_url,
    )
    db.add(ip)
    db.commit()
    db.refresh(ip)
    return ip


@router.post("/{collaboration_id}/impact", response_model=ImpactReportOut, status_code=status.HTTP_201_CREATED)
def add_impact(collaboration_id: str, payload: ImpactReportIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _managed_collaboration(db, current_user, collaboration_id)
    r = SocialImpactReport(collaboration_id=collaboration_id, **payload.model_dump())
    db.add(r)
    db.commit()
    db.refresh(r)
    return r
