from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import threading
import time
from uuid import uuid4

from fastapi import HTTPException, Request
import jwt
from pwdlib import PasswordHash

from app.config import settings

password_hasher = PasswordHash.recommended()
_dummy_hash = password_hasher.hash('not-a-real-account-password')
_attempts: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    return password_hasher.verify(password, hashed or _dummy_hash) and hashed is not None


def create_access_token(user_id: str):
    now = datetime.now(timezone.utc)
    return jwt.encode({'sub': user_id, 'jti': str(uuid4()), 'iat': now, 'exp': now + timedelta(minutes=settings.access_token_minutes), 'iss': 'secondserve', 'aud': 'secondserve-api'}, settings.secret_key, algorithm='HS256')


def decode_access_token(token: str):
    try:
        return jwt.decode(token, settings.secret_key, algorithms=['HS256'], issuer='secondserve', audience='secondserve-api', options={'require': ['sub', 'jti', 'iat', 'exp']})
    except jwt.InvalidTokenError:
        raise HTTPException(401, 'Session expired or invalid. Please sign in again.', headers={'WWW-Authenticate': 'Bearer'})


def throttle_auth(request: Request):
    """Per-process abuse protection. Use an edge rate limiter when scaling workers."""
    key = request.client.host if request.client else 'unknown'
    stamp = time.monotonic()
    with _lock:
        # Bound memory even if an attacker cycles addresses.
        if len(_attempts) > 10000:
            stale = [ip for ip, values in _attempts.items() if not values or values[-1] < stamp - 60]
            for ip in stale:
                _attempts.pop(ip, None)
        bucket = _attempts[key]
        while bucket and bucket[0] < stamp - 60:
            bucket.popleft()
        if len(bucket) >= 30:
            raise HTTPException(429, 'Too many sign-in attempts. Try again in a minute.', headers={'Retry-After': '60'})
        bucket.append(stamp)
