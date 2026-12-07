from fastapi import APIRouter, Depends, HTTPException
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Upload, User
from app.schemas.auth import PROFILE_SCHEMAS, UserUpdate
from app.schemas.responses import UserOut
from app.services.serializers import simple_dict, user_dict
from app.services.workflow import audit

router = APIRouter(prefix='/users', tags=['Users'])


@router.patch('/me', response_model=UserOut, response_model_exclude_unset=True, summary='Update editable account and role profile fields')
def update_me(payload: UserUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if payload.name is not None:
        user.name = payload.name
    if payload.phone is not None:
        user.phone = payload.phone
    if payload.profile is not None:
        if user.role == 'ADMIN':
            if payload.profile:
                raise HTTPException(422, 'Admin accounts do not have a role profile')
        else:
            profile = user.donor_profile or user.ngo_profile or user.volunteer_profile
            schema = PROFILE_SCHEMAS[user.role]
            # Only allow the input schema fields; verification controls are admin-only.
            unknown = set(payload.profile) - set(schema.model_fields)
            if unknown:
                raise HTTPException(422, f'Profile fields cannot be updated: {", ".join(sorted(unknown))}')
            current = {key: getattr(profile, key) for key in schema.model_fields}
            try:
                validated = schema.model_validate({**current, **payload.profile}).model_dump()
            except ValidationError as exc:
                raise HTTPException(422, 'Invalid profile: ' + '; '.join(error['msg'] for error in exc.errors()))
            document_id = validated.get('verification_document_id')
            if document_id:
                upload = db.get(Upload, document_id)
                if not upload or upload.owner_id != user.id or upload.purpose != 'VERIFICATION':
                    raise HTTPException(422, 'Verification document must be an uploaded document belonging to your account')
            identity_fields = {'organization_name', 'registration_number', 'contact_person', 'address', 'city', 'district', 'state', 'pincode', 'latitude', 'longitude', 'verification_document_id'}
            requires_reverification = user.role == 'NGO' and any(key in payload.profile and current[key] != validated[key] for key in identity_fields)
            for key, value in validated.items():
                setattr(profile, key, value)
            if requires_reverification:
                profile.verification_status = 'PENDING'
                profile.verification_reason = None
                profile.verified_at = None
    audit(db, user.id, 'PROFILE_UPDATED', 'user', user.id)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'NGO registration number is already registered')
    return user_dict(user)
