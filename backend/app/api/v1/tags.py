from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.tag import Tag
from app.models.user import User
from app.schemas.extra import TagOut
from app.services.privacy import has_contact_details

router = APIRouter(prefix="/tags", tags=["tags"])


@router.get("", response_model=list[TagOut])
def list_tags(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """List the domain taxonomy (categories)."""
    tags = db.query(Tag).order_by(Tag.name).all()
    return [tag for tag in tags if not has_contact_details(tag.name)]
