from datetime import datetime

from sqlalchemy import inspect, select
from sqlalchemy.orm import object_session

from app.models import AuditLog
from app.services.matching import distance_km, match_donation
from app.services.workflow import as_utc


def simple_dict(obj):
    result = {}
    for column in inspect(type(obj)).columns:
        value = getattr(obj, column.key)
        result[column.key] = as_utc(value).isoformat() if isinstance(value, datetime) else value
    return result


def user_dict(user, include_private=True):
    profile = user.donor_profile or user.ngo_profile or user.volunteer_profile
    profile_data = simple_dict(profile) if profile else {}
    profile_data.pop('user_id', None)
    if not include_private:
        profile_data = {k: v for k, v in profile_data.items() if k in {'organization_name', 'city', 'verification_status', 'vehicle_type'}}
    result = {'id': user.id, 'name': user.name, 'role': user.role, 'profile': profile_data}
    if include_private:
        result.update(email=user.email, phone=user.phone, is_active=user.is_active, created_at=as_utc(user.created_at).isoformat())
    return result


def donation_dict(donation, user=None, detail=False):
    participant = bool(user and (user.role == 'ADMIN' or user.id in {donation.donor_id, donation.ngo_id, donation.volunteer_id}))
    result = simple_dict(donation)
    result.pop('version', None)
    if not participant:
        for key in ('pickup_address', 'latitude', 'longitude', 'special_instructions', 'cancellation_reason'):
            result.pop(key, None)
    result['donor'] = user_dict(donation.donor, include_private=False)
    result['ngo'] = user_dict(donation.ngo, include_private=False) if donation.ngo else None
    result['volunteer'] = user_dict(donation.volunteer, include_private=False) if donation.volunteer else None
    # Share only contact and destination fields required for this transaction.
    for person in ('donor', 'ngo', 'volunteer'):
        source = getattr(donation, person)
        if result[person] and participant:
            result[person]['phone'] = source.phone
            if person == 'ngo' and source.ngo_profile:
                for key in ('address', 'latitude', 'longitude'):
                    result[person]['profile'][key] = getattr(source.ngo_profile, key)
    result['image_url'] = f'/api/uploads/{donation.image_id}' if donation.image_id else None
    profile = (user.ngo_profile or user.volunteer_profile or user.donor_profile) if user else None
    result['distance_km'] = distance_km(donation.latitude, donation.longitude, profile.latitude, profile.longitude) if profile else None
    if user and user.role == 'NGO' and profile:
        result.update(match_donation(donation, profile))
    if detail:
        result['pickup'] = simple_dict(donation.pickup) if donation.pickup and participant else None
        manages_requests = user and (user.role == 'ADMIN' or user.id == donation.donor_id)
        result['requests'] = [dict(simple_dict(request), ngo=user_dict(request.ngo, include_private=False)) for request in donation.requests if manages_requests or (user and request.ngo_id == user.id)]
        db = object_session(donation)
        events = db.scalars(select(AuditLog).where(AuditLog.entity_type == 'donation', AuditLog.entity_id == donation.id).order_by(AuditLog.created_at)).all() if participant and db else []
        result['events'] = [{'id': e.id, 'action': e.action, 'details': e.details, 'created_at': as_utc(e.created_at).isoformat()} for e in events]
    return result
