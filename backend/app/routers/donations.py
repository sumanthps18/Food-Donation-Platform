from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import ValidationError
from sqlalchemy import exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, require_roles
from app.models import Donation, DonationRequest, FoodCategory, NGOProfile, Pickup, Upload, User
from app.schemas.donations import AcceptInput, DonationCreate, DonationUpdate, ReasonInput, RequestInput
from app.schemas.responses import DonationOut, DonationPage, DonationRequestOut, DonationStatus
from app.services.matching import distance_expression, score_expression
from app.services.serializers import donation_dict, simple_dict
from app.services.workflow import audit, as_utc, ensure_fresh, expire_donations, get_locked_donation, notify, require_verified_ngo, transition, utcnow

router = APIRouter(prefix='/donations', tags=['Donations'])


def validate_assets(db, payload, user):
    category = db.scalar(select(FoodCategory).where(FoodCategory.name == payload.category, FoodCategory.is_active.is_(True)))
    if not category:
        raise HTTPException(422, 'Select an active food category')
    if payload.image_id:
        image = db.get(Upload, payload.image_id)
        if not image or image.owner_id != user.id or image.purpose != 'FOOD_IMAGE':
            raise HTTPException(422, 'Food image must be your own uploaded food image')


def ensure_can_view(donation, user):
    if user.role == 'ADMIN' or user.id in {donation.donor_id, donation.ngo_id, donation.volunteer_id}:
        return
    if donation.status in {'AVAILABLE', 'REQUESTED'}:
        return
    if user.role == 'NGO' and any(r.ngo_id == user.id for r in donation.requests):
        return
    if user.role == 'VOLUNTEER' and donation.status == 'ACCEPTED' and donation.ngo_confirmed:
        return
    raise HTTPException(403, 'This donation is available only to its participants')


@router.get('', response_model=DonationPage, response_model_exclude_unset=True, summary='Search donations with privacy-aware pagination')
def list_donations(
    q: str = Query('', max_length=180), category: str | None = None, city: str | None = None,
    min_servings: int | None = Query(None, ge=1), max_hours: float | None = Query(None, gt=0),
    dietary_type: Literal['VEGETARIAN', 'NON_VEGETARIAN', 'VEGAN'] | None = None,
    sort: Literal['recent', 'nearest', 'expiring', 'quantity', 'recommended'] = 'recent',
    page: int = Query(1, ge=1), page_size: int = Query(12, ge=1, le=100),
    mine: bool = False, status: DonationStatus | None = None, max_distance_km: float | None = Query(None, gt=0),
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    expire_donations(db)
    query = select(Donation)
    if mine:
        if user.role == 'DONOR':
            query = query.where(Donation.donor_id == user.id)
        elif user.role == 'NGO':
            query = query.where(or_(Donation.ngo_id == user.id, exists().where(DonationRequest.donation_id == Donation.id, DonationRequest.ngo_id == user.id)))
        elif user.role == 'VOLUNTEER':
            query = query.where(Donation.volunteer_id == user.id)
    elif user.role != 'ADMIN':
        query = query.where(Donation.status.in_(['AVAILABLE', 'REQUESTED']), Donation.expires_at > utcnow(), Donation.pickup_end > utcnow())
    if q:
        escaped = q.replace('%', '\\%').replace('_', '\\_')
        query = query.where(or_(Donation.title.ilike(f'%{escaped}%', escape='\\'), Donation.description.ilike(f'%{escaped}%', escape='\\')))
    if category:
        query = query.where(Donation.category == category)
    if city:
        query = query.where(Donation.city.ilike(f'%{city.replace("%", "").replace("_", "")}%'))
    if min_servings:
        query = query.where(Donation.servings >= min_servings)
    if max_hours:
        query = query.where(Donation.expires_at <= utcnow() + timedelta(hours=max_hours))
    if dietary_type:
        query = query.where(Donation.dietary_type == dietary_type)
    if status:
        query = query.where(Donation.status == status)
    profile = user.ngo_profile or user.volunteer_profile or user.donor_profile
    distance = distance_expression(profile)
    if max_distance_km:
        if distance is None:
            raise HTTPException(422, 'Add coordinates to your profile before searching by distance')
        query = query.where(distance <= max_distance_km)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    if sort == 'recommended' and user.ngo_profile:
        order = score_expression(user.ngo_profile).desc()
    elif sort == 'nearest' and distance is not None:
        order = distance.asc()
    else:
        order = {'expiring': Donation.expires_at.asc(), 'quantity': Donation.servings.desc()}.get(sort, Donation.created_at.desc())
    records = db.scalars(query.order_by(order, Donation.id).offset((page-1)*page_size).limit(page_size)).all()
    return {'items': [donation_dict(d, user) for d in records], 'total': total, 'page': page, 'page_size': page_size}


@router.post('', status_code=201, response_model=DonationOut, response_model_exclude_unset=True, summary='Publish accurately described, safely packaged surplus food')
def create_donation(payload: DonationCreate, db: Session = Depends(get_db), user: User = Depends(require_roles('DONOR'))):
    validate_assets(db, payload, user)
    donation = Donation(donor_id=user.id, **payload.model_dump())
    db.add(donation)
    db.flush()
    audit(db, user.id, 'DONATION_CREATED', 'donation', donation.id, {'to': 'AVAILABLE'})
    matches = db.scalars(select(NGOProfile).join(User, User.id == NGOProfile.user_id).where(NGOProfile.verification_status == 'VERIFIED', User.is_active.is_(True), func.lower(NGOProfile.city) == payload.city.lower())).all()
    for profile in matches:
        if not profile.required_categories or payload.category in profile.required_categories:
            notify(db, profile.user_id, 'New food near you', f'“{donation.title}” offers {donation.servings} servings in {donation.city}.', 'MATCH')
    db.commit()
    return donation_dict(donation, user, detail=True)


@router.get('/{donation_id}', response_model=DonationOut, response_model_exclude_unset=True, summary='Inspect a donation and the permitted coordination details')
def get_donation(donation_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    expire_donations(db)
    donation = db.get(Donation, donation_id)
    if not donation:
        raise HTTPException(404, 'Donation not found')
    ensure_can_view(donation, user)
    return donation_dict(donation, user, detail=True)


@router.patch('/{donation_id}', response_model=DonationOut, response_model_exclude_unset=True, summary='Edit your donation before it is accepted')
def edit_donation(donation_id: str, payload: DonationUpdate, db: Session = Depends(get_db), user: User = Depends(require_roles('DONOR'))):
    donation = get_locked_donation(db, donation_id)
    if donation.donor_id != user.id:
        raise HTTPException(403, 'You can edit only your own donations')
    if donation.status not in {'AVAILABLE', 'REQUESTED'}:
        raise HTTPException(409, 'Donation can only be edited before acceptance')
    fields = {key: getattr(donation, key) for key in DonationCreate.model_fields}
    for key in ('prepared_at', 'expires_at', 'pickup_start', 'pickup_end'):
        fields[key] = as_utc(fields[key])
    try:
        validated = DonationCreate.model_validate({**fields, **payload.model_dump(exclude_unset=True)})
    except ValidationError as exc:
        raise HTTPException(422, 'Invalid donation: ' + '; '.join(error['msg'] for error in exc.errors()))
    validate_assets(db, validated, user)
    for key, value in validated.model_dump().items():
        setattr(donation, key, value)
    audit(db, user.id, 'DONATION_UPDATED', 'donation', donation.id)
    for request in donation.requests:
        if request.status == 'PENDING':
            notify(db, request.ngo_id, 'Donation details updated', f'The donor updated “{donation.title}”. Please review its details.')
    db.commit()
    return donation_dict(donation, user, detail=True)


@router.post('/{donation_id}/cancel', response_model=DonationOut, response_model_exclude_unset=True, summary='Cancel before food has been collected')
def cancel_donation(donation_id: str, payload: ReasonInput, db: Session = Depends(get_db), user: User = Depends(require_roles('DONOR', 'ADMIN'))):
    donation = get_locked_donation(db, donation_id)
    if user.role != 'ADMIN' and donation.donor_id != user.id:
        raise HTTPException(403, 'You can cancel only your own donations')
    transition(db, donation, 'CANCELLED', user.id, payload.reason)
    donation.cancellation_reason = payload.reason
    for request in donation.requests:
        if request.status == 'PENDING':
            request.status = 'REJECTED'
    db.commit()
    return donation_dict(donation, user, detail=True)


@router.post('/{donation_id}/requests', status_code=201, response_model=DonationRequestOut, response_model_exclude_unset=True, summary='Request food as a verified NGO')
def request_donation(donation_id: str, payload: RequestInput, db: Session = Depends(get_db), user: User = Depends(require_roles('NGO'))):
    require_verified_ngo(user)
    donation = get_locked_donation(db, donation_id)
    ensure_fresh(donation)
    if donation.status not in {'AVAILABLE', 'REQUESTED'}:
        raise HTTPException(409, 'Donation is no longer available for requests')
    if any(r.ngo_id == user.id for r in donation.requests):
        raise HTTPException(409, 'You have already requested this donation')
    item = DonationRequest(donation_id=donation.id, ngo_id=user.id, message=payload.message)
    db.add(item)
    if donation.status == 'AVAILABLE':
        transition(db, donation, 'REQUESTED', user.id)
    notify(db, donation.donor_id, 'A community is ready for your food', f'{user.ngo_profile.organization_name} requested “{donation.title}”.')
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'You have already requested this donation')
    return simple_dict(item)


@router.post('/{donation_id}/accept', response_model=DonationOut, response_model_exclude_unset=True, summary='Select a requesting verified NGO')
def accept_request(donation_id: str, payload: AcceptInput, db: Session = Depends(get_db), user: User = Depends(require_roles('DONOR', 'ADMIN'))):
    donation = get_locked_donation(db, donation_id)
    if user.role != 'ADMIN' and donation.donor_id != user.id:
        raise HTTPException(403, 'You can accept requests only for your own donations')
    ensure_fresh(donation)
    if donation.status != 'REQUESTED':
        raise HTTPException(409, 'Donation must have a pending request before acceptance')
    request = next((r for r in donation.requests if r.id == payload.request_id), None)
    if not request or request.status != 'PENDING':
        raise HTTPException(404, 'Pending donation request not found')
    require_verified_ngo(request.ngo)
    if not request.ngo.is_active:
        raise HTTPException(409, 'Receiving NGO account is suspended')
    donation.ngo_id = request.ngo_id
    donation.ngo = request.ngo
    donation.ngo_confirmed = True
    for other in donation.requests:
        other.status = 'ACCEPTED' if other.id == request.id else 'REJECTED'
        if other.id != request.id:
            notify(db, other.ngo_id, 'Donation matched elsewhere', f'“{donation.title}” has been assigned to another NGO.')
    transition(db, donation, 'ACCEPTED', user.id)
    if donation.pickup:
        donation.pickup.status = 'AVAILABLE'
    else:
        donation.pickup = Pickup(status='AVAILABLE')
    db.commit()
    return donation_dict(donation, user, detail=True)


@router.post('/{donation_id}/confirm', response_model=DonationOut, response_model_exclude_unset=True, summary='Accept an administrator-assigned donation as the receiving NGO')
def confirm_assignment(donation_id: str, db: Session = Depends(get_db), user: User = Depends(require_roles('NGO'))):
    require_verified_ngo(user)
    donation = get_locked_donation(db, donation_id)
    ensure_fresh(donation)
    if donation.ngo_id != user.id:
        raise HTTPException(403, 'Only the receiving NGO can confirm this assignment')
    if donation.status != 'ACCEPTED':
        raise HTTPException(409, 'Only accepted donations can be confirmed')
    donation.ngo_confirmed = True
    audit(db, user.id, 'NGO_ASSIGNMENT_CONFIRMED', 'donation', donation.id)
    notify(db, donation.donor_id, 'NGO confirmed your food', f'{user.ngo_profile.organization_name} confirmed “{donation.title}”.')
    db.commit()
    return donation_dict(donation, user, detail=True)


@router.post('/{donation_id}/reject', response_model=DonationOut, response_model_exclude_unset=True, summary='Withdraw your request or reject assigned food before pickup')
def reject_donation(donation_id: str, payload: ReasonInput, db: Session = Depends(get_db), user: User = Depends(require_roles('NGO'))):
    donation = get_locked_donation(db, donation_id)
    request = next((r for r in donation.requests if r.ngo_id == user.id), None)
    if donation.ngo_id == user.id:
        if donation.status not in {'ACCEPTED', 'VOLUNTEER_ASSIGNED', 'VOLUNTEER_ACCEPTED'}:
            raise HTTPException(409, 'Assigned food cannot be rejected after pickup')
        transition(db, donation, 'AVAILABLE', user.id, payload.reason)
        donation.ngo_id = None
        donation.ngo = None
        donation.ngo_confirmed = False
        donation.volunteer_id = None
        donation.volunteer = None
        if donation.pickup:
            donation.pickup.volunteer_id = None
            donation.pickup.status = 'CANCELLED'
            donation.pickup.cancel_reason = payload.reason
        if request:
            request.status = 'REJECTED'
    elif request and request.status == 'PENDING' and donation.status == 'REQUESTED':
        request.status = 'REJECTED'
        if not any(r.status == 'PENDING' for r in donation.requests):
            transition(db, donation, 'AVAILABLE', user.id, payload.reason)
    else:
        raise HTTPException(409, 'No active request or assignment can be rejected')
    audit(db, user.id, 'NGO_REJECTED_DONATION', 'donation', donation.id, {'reason': payload.reason})
    db.commit()
    return donation_dict(donation, user, detail=True)


@router.post('/{donation_id}/complete', response_model=DonationOut, response_model_exclude_unset=True, summary='Confirm receipt after the volunteer marks delivery')
def complete_donation(donation_id: str, db: Session = Depends(get_db), user: User = Depends(require_roles('NGO', 'ADMIN'))):
    donation = get_locked_donation(db, donation_id)
    if user.role != 'ADMIN' and donation.ngo_id != user.id:
        raise HTTPException(403, 'Only the receiving NGO can confirm receipt')
    transition(db, donation, 'COMPLETED', user.id)
    if donation.pickup:
        donation.pickup.completed_at = utcnow()
    db.commit()
    return donation_dict(donation, user, detail=True)
