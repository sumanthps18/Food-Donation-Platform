from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Donation, Notification

TERMINAL_STATUSES = {'COMPLETED', 'CANCELLED', 'EXPIRED'}
EXPIRABLE_STATUSES = {'AVAILABLE', 'REQUESTED', 'ACCEPTED', 'VOLUNTEER_ASSIGNED', 'VOLUNTEER_ACCEPTED', 'PICKED_UP', 'IN_TRANSIT'}
TRANSITIONS = {
    'AVAILABLE': {'REQUESTED', 'ACCEPTED', 'CANCELLED', 'EXPIRED'},
    'REQUESTED': {'ACCEPTED', 'AVAILABLE', 'CANCELLED', 'EXPIRED'},
    'ACCEPTED': {'VOLUNTEER_ASSIGNED', 'VOLUNTEER_ACCEPTED', 'AVAILABLE', 'CANCELLED', 'EXPIRED'},
    'VOLUNTEER_ASSIGNED': {'VOLUNTEER_ACCEPTED', 'ACCEPTED', 'AVAILABLE', 'CANCELLED', 'EXPIRED'},
    'VOLUNTEER_ACCEPTED': {'PICKED_UP', 'ACCEPTED', 'AVAILABLE', 'CANCELLED', 'EXPIRED'},
    'PICKED_UP': {'IN_TRANSIT', 'EXPIRED'},
    'IN_TRANSIT': {'DELIVERED', 'EXPIRED'},
    'DELIVERED': {'COMPLETED'},
}


def utcnow():
    return datetime.now(timezone.utc)


def as_utc(value):
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def notify(db, user_id, title, message, notification_type='DONATION'):
    if user_id:
        db.add(Notification(user_id=user_id, title=title, message=message, notification_type=notification_type))


def audit(db, actor_id, action, entity_type, entity_id, details=None):
    db.add(AuditLog(actor_id=actor_id, action=action, entity_type=entity_type, entity_id=entity_id, details=details or {}))


def transition(db, donation, target, actor_id, reason=None):
    previous = donation.status
    if target not in TRANSITIONS.get(previous, set()):
        raise HTTPException(409, f'Invalid donation status: cannot change {previous} to {target}')
    donation.status = target
    if donation.pickup and target not in {'REQUESTED', 'AVAILABLE'}:
        donation.pickup.status = 'AVAILABLE' if target == 'ACCEPTED' else ('ASSIGNED' if target == 'VOLUNTEER_ASSIGNED' else target)
    audit(db, actor_id, 'DONATION_STATUS_CHANGED', 'donation', donation.id, {'from': previous, 'to': target, **({'reason': reason} if reason else {})})
    label = target.lower().replace('_', ' ')
    for user_id in {donation.donor_id, donation.ngo_id, donation.volunteer_id} - {None, actor_id}:
        notify(db, user_id, f'Donation {label}', f'“{donation.title}” is now {label}.')


def expire_donations(db: Session):
    donations = db.scalars(select(Donation).where(Donation.status.in_(EXPIRABLE_STATUSES), Donation.expires_at <= utcnow()).with_for_update(skip_locked=True)).all()
    for donation in donations:
        transition(db, donation, 'EXPIRED', None, 'Consume-before time has passed')
        for request in donation.requests:
            if request.status == 'PENDING':
                request.status = 'REJECTED'
    if donations:
        db.commit()
    return len(donations)


def get_locked_donation(db: Session, donation_id: str):
    donation = db.scalar(select(Donation).where(Donation.id == donation_id).with_for_update())
    if not donation:
        raise HTTPException(404, 'Donation not found')
    if donation.status in EXPIRABLE_STATUSES and as_utc(donation.expires_at) <= utcnow():
        transition(db, donation, 'EXPIRED', None, 'Consume-before time has passed')
        for request in donation.requests:
            if request.status == 'PENDING':
                request.status = 'REJECTED'
        db.commit()
    return donation


def ensure_fresh(donation, require_window=True):
    if donation.status == 'EXPIRED' or as_utc(donation.expires_at) <= utcnow():
        raise HTTPException(409, 'Donation already expired')
    if require_window and as_utc(donation.pickup_end) <= utcnow():
        raise HTTPException(409, 'Pickup window has ended')


def require_verified_ngo(user):
    if user.role != 'NGO' or not user.ngo_profile or user.ngo_profile.verification_status != 'VERIFIED':
        raise HTTPException(403, 'NGO not verified. Complete verification before requesting food.')
