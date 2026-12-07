from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import Donation, NGOProfile, Pickup, User
from app.schemas.donations import AssignInput, ReasonInput, TransitionInput
from app.schemas.responses import DonationOut, DonationPage, UserPage
from app.services.matching import distance_km
from app.services.serializers import donation_dict, user_dict
from app.services.workflow import as_utc, ensure_fresh, expire_donations, get_locked_donation, notify, require_verified_ngo, transition, utcnow

router = APIRouter(prefix='/pickups', tags=['Pickup operations'])
volunteers_router = APIRouter(prefix='/volunteers', tags=['Volunteers'])


def ensure_destination(donation):
    if not donation.ngo or not donation.ngo.is_active:
        raise HTTPException(409, 'The receiving NGO is unavailable. Contact an administrator.')
    require_verified_ngo(donation.ngo)
    if not donation.ngo_confirmed:
        raise HTTPException(409, 'The receiving NGO must confirm this donation before pickup')


def assign_volunteer(db, donation, volunteer, actor, assigned=False):
    ensure_fresh(donation)
    ensure_destination(donation)
    if donation.status != 'ACCEPTED' or donation.volunteer_id:
        raise HTTPException(409, 'Pickup already assigned or unavailable')
    donation.volunteer_id = volunteer.id
    donation.volunteer = volunteer
    pickup = donation.pickup
    if not pickup:
        pickup = Pickup()
        donation.pickup = pickup
    pickup.volunteer_id = volunteer.id
    pickup.volunteer = volunteer
    profile = donation.ngo.ngo_profile
    pickup.distance_km = distance_km(donation.latitude, donation.longitude, profile.latitude, profile.longitude) or 0
    pickup.cancel_reason = None
    pickup.accepted_at = None if assigned else utcnow()
    pickup.picked_up_at = None
    pickup.delivered_at = None
    pickup.completed_at = None
    transition(db, donation, 'VOLUNTEER_ASSIGNED' if assigned else 'VOLUNTEER_ACCEPTED', actor.id)
    if assigned:
        notify(db, volunteer.id, 'A pickup is waiting for you', f'You have been assigned “{donation.title}”. Open the task to accept it.', 'PICKUP')


@router.get('', response_model=DonationPage, response_model_exclude_unset=True, summary='List available tasks or your pickup history')
def list_pickups(mine: bool = False, page: int = Query(1, ge=1), page_size: int = Query(12, ge=1, le=100), db: Session = Depends(get_db), user: User = Depends(require_roles('VOLUNTEER', 'ADMIN'))):
    expire_donations(db)
    query = select(Donation).join(Pickup)
    if mine and user.role == 'VOLUNTEER':
        query = query.where(Pickup.volunteer_id == user.id)
    elif user.role == 'VOLUNTEER':
        eligible_ngos = select(User.id).join(NGOProfile, NGOProfile.user_id == User.id).where(User.is_active.is_(True), NGOProfile.verification_status == 'VERIFIED')
        query = query.where(Donation.status == 'ACCEPTED', Donation.ngo_confirmed.is_(True), Donation.pickup_end > utcnow(), Donation.expires_at > utcnow(), Donation.ngo_id.in_(eligible_ngos))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.scalars(query.order_by(Donation.expires_at, Donation.id).offset((page-1)*page_size).limit(page_size)).all()
    return {'items': [donation_dict(d, user, detail=True) for d in items], 'total': total, 'page': page, 'page_size': page_size}


@router.post('/{donation_id}/claim', response_model=DonationOut, response_model_exclude_unset=True, summary='Accept an available pickup task')
def claim_pickup(donation_id: str, db: Session = Depends(get_db), user: User = Depends(require_roles('VOLUNTEER'))):
    donation = get_locked_donation(db, donation_id)
    assign_volunteer(db, donation, user, user)
    db.commit()
    return donation_dict(donation, user, detail=True)


@router.post('/{donation_id}/assign', response_model=DonationOut, response_model_exclude_unset=True, summary='Assign a volunteer to a confirmed NGO donation')
def assign_pickup(donation_id: str, payload: AssignInput, db: Session = Depends(get_db), user: User = Depends(require_roles('ADMIN'))):
    donation = get_locked_donation(db, donation_id)
    volunteer = db.get(User, payload.volunteer_id)
    if not volunteer or volunteer.role != 'VOLUNTEER' or not volunteer.is_active:
        raise HTTPException(404, 'Active volunteer not found')
    assign_volunteer(db, donation, volunteer, user, assigned=True)
    db.commit()
    return donation_dict(donation, user, detail=True)


@router.post('/{donation_id}/transition', response_model=DonationOut, response_model_exclude_unset=True, summary='Accept, collect, start transit or deliver an assigned task')
def transition_pickup(donation_id: str, payload: TransitionInput, db: Session = Depends(get_db), user: User = Depends(require_roles('VOLUNTEER'))):
    donation = get_locked_donation(db, donation_id)
    if donation.volunteer_id != user.id:
        raise HTTPException(403, 'This pickup is assigned to another volunteer')
    ensure_fresh(donation, require_window=payload.status in {'VOLUNTEER_ACCEPTED', 'PICKED_UP'})
    ensure_destination(donation)
    if payload.status == 'PICKED_UP' and as_utc(donation.pickup_start) > utcnow():
        raise HTTPException(409, 'The pickup window has not started yet')
    transition(db, donation, payload.status, user.id)
    pickup = donation.pickup
    if payload.status == 'VOLUNTEER_ACCEPTED':
        pickup.accepted_at = utcnow()
    elif payload.status == 'PICKED_UP':
        pickup.picked_up_at = utcnow()
    elif payload.status == 'DELIVERED':
        pickup.delivered_at = utcnow()
    db.commit()
    return donation_dict(donation, user, detail=True)


@router.post('/{donation_id}/cancel', response_model=DonationOut, response_model_exclude_unset=True, summary='Release an assigned task with a reason before collection')
def cancel_pickup(donation_id: str, payload: ReasonInput, db: Session = Depends(get_db), user: User = Depends(require_roles('VOLUNTEER', 'ADMIN'))):
    donation = get_locked_donation(db, donation_id)
    if user.role != 'ADMIN' and donation.volunteer_id != user.id:
        raise HTTPException(403, 'This pickup is assigned to another volunteer')
    if donation.status not in {'VOLUNTEER_ASSIGNED', 'VOLUNTEER_ACCEPTED'}:
        raise HTTPException(409, 'A pickup can only be released before food is collected; report any in-transit issue')
    transition(db, donation, 'ACCEPTED', user.id, payload.reason)
    donation.volunteer_id = None
    donation.volunteer = None
    donation.pickup.volunteer_id = None
    donation.pickup.volunteer = None
    donation.pickup.cancel_reason = payload.reason
    db.commit()
    return donation_dict(donation, user, detail=True)


@volunteers_router.get('', response_model=UserPage, response_model_exclude_unset=True, summary='List active volunteers for administrator assignment')
def volunteer_directory(page: int = Query(1, ge=1), page_size: int = Query(100, ge=1, le=100), db: Session = Depends(get_db), user: User = Depends(require_roles('ADMIN'))):
    query = select(User).where(User.role == 'VOLUNTEER', User.is_active.is_(True))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    volunteers = db.scalars(query.order_by(User.name, User.id).offset((page - 1) * page_size).limit(page_size)).all()
    return {'items': [user_dict(v) for v in volunteers], 'total': total, 'page': page, 'page_size': page_size}
