from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import bearer, get_current_user
from app.models import DonorProfile, NGOProfile, RevokedToken, User, VolunteerProfile
from app.schemas.auth import LoginInput, RegisterInput
from app.schemas.responses import AuthOut, MessageOut, UserOut
from app.security import create_access_token, decode_access_token, hash_password, throttle_auth, verify_password
from app.services.serializers import user_dict
from app.services.workflow import audit, notify

router = APIRouter(prefix='/auth', tags=['Authentication'])
PROFILE_MODELS = {'DONOR': DonorProfile, 'NGO': NGOProfile, 'VOLUNTEER': VolunteerProfile}


@router.post('/register', status_code=201, response_model=UserOut, response_model_exclude_unset=True, summary='Register as a donor, NGO or volunteer')
def register(payload: RegisterInput, request: Request, db: Session = Depends(get_db)):
    throttle_auth(request)
    email = str(payload.email).lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, 'An account with this email already exists')
    user = User(name=payload.name, email=email, phone=payload.phone, password_hash=hash_password(payload.password), role=payload.role)
    db.add(user)
    try:
        db.flush()
        profile = PROFILE_MODELS[payload.role](user_id=user.id, **payload.profile)
        db.add(profile)
        audit(db, user.id, 'USER_REGISTERED', 'user', user.id, {'role': user.role})
        notify(db, user.id, 'Welcome to Second Serve', 'Complete your profile and start making a difference.', 'ACCOUNT')
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Email or NGO registration number is already registered')
    db.refresh(user)
    return user_dict(user)


@router.post('/login', response_model=AuthOut, response_model_exclude_unset=True, summary='Exchange credentials for a short-lived JWT')
def login(payload: LoginInput, request: Request, db: Session = Depends(get_db)):
    throttle_auth(request)
    user = db.scalar(select(User).where(User.email == str(payload.email).lower()))
    valid = verify_password(payload.password, user.password_hash if user else None)
    if not valid or not user or not user.is_active:
        raise HTTPException(401, 'Invalid credentials or unavailable account', headers={'WWW-Authenticate': 'Bearer'})
    return {'access_token': create_access_token(user.id), 'token_type': 'bearer', 'user': user_dict(user)}


@router.get('/me', response_model=UserOut, response_model_exclude_unset=True, summary='Read the authenticated account and private profile')
def me(user: User = Depends(get_current_user)):
    return user_dict(user)


@router.post('/logout', response_model=MessageOut, summary='Revoke the current JWT immediately')
def logout(credentials: HTTPAuthorizationCredentials = Depends(bearer), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    claims = decode_access_token(credentials.credentials)
    db.add(RevokedToken(jti=claims['jti'], expires_at=datetime.fromtimestamp(claims['exp'], timezone.utc)))
    db.commit()
    return {'message': 'Signed out successfully'}
