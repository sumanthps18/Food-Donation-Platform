from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import Donation, User
from app.schemas.responses import DonationPage
from app.services.matching import score_expression
from app.services.serializers import donation_dict
from app.services.workflow import expire_donations, require_verified_ngo, utcnow

router = APIRouter(prefix='/ngos', tags=['NGOs'])


@router.get('/recommendations', response_model=DonationPage, response_model_exclude_unset=True, summary='Rank nearby donations by distance, needs, capacity and expiry')
def recommendations(page: int = Query(1, ge=1), page_size: int = Query(12, ge=1, le=100), db: Session = Depends(get_db), user: User = Depends(require_roles('NGO'))):
    require_verified_ngo(user)
    expire_donations(db)
    now = utcnow()
    query = select(Donation).where(Donation.status.in_(['AVAILABLE', 'REQUESTED']), Donation.expires_at > now, Donation.pickup_end > now)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(
        query.order_by(score_expression(user.ngo_profile, now).desc(), Donation.expires_at, Donation.id)
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {'items': [donation_dict(d, user) for d in rows], 'total': total, 'page': page, 'page_size': page_size}
