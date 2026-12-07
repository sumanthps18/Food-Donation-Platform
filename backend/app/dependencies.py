from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import RevokedToken, User
from app.security import decode_access_token

bearer = HTTPBearer(auto_error=False)


def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if credentials is None:
        raise HTTPException(401, 'Please sign in to continue.', headers={'WWW-Authenticate': 'Bearer'})
    claims = decode_access_token(credentials.credentials)
    if db.get(RevokedToken, claims['jti']):
        raise HTTPException(401, 'Session has been signed out.', headers={'WWW-Authenticate': 'Bearer'})
    user = db.get(User, claims['sub'])
    if not user or not user.is_active:
        raise HTTPException(401, 'Account unavailable. Contact the platform administrator.')
    return user


def require_roles(*roles: str):
    def dependency(user: User = Depends(get_current_user)):
        if user.role not in roles:
            raise HTTPException(403, 'Unauthorized access for this role')
        return user
    return dependency
