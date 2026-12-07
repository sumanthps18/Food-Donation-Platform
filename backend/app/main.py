import asyncio
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.config import settings
from app.database import SessionLocal
from app.middleware import RequestBodyLimitMiddleware
from app.routers import auth, donations, ngos, pickups, users
from app.schemas.responses import HealthOut
from app.services.workflow import expire_donations

logger = logging.getLogger('secondserve')


def sweep_expiry():
    with SessionLocal() as db:
        expire_donations(db)


async def expiry_loop():
    while True:
        try:
            await asyncio.to_thread(sweep_expiry)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception('Automatic expiry sweep failed')
        await asyncio.sleep(max(10, settings.expiry_interval_seconds))


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(expiry_loop())
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


app = FastAPI(
    title='Second Serve API', version='1.0.0',
    description='Food rescue coordination with verified NGOs, role-based permissions, private locations, and audited pickup transitions. All timestamps use UTC; quantities are kilograms and servings.',
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False, allow_methods=['GET', 'POST', 'PATCH', 'OPTIONS'], allow_headers=['Authorization', 'Content-Type'])
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
app.add_middleware(RequestBodyLimitMiddleware, upload_limit=settings.max_upload_bytes)


@app.middleware('http')
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    if request.headers.get('authorization'):
        response.headers['Cache-Control'] = 'no-store'
    if settings.app_env == 'production':
        response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    return response


@app.exception_handler(StaleDataError)
async def concurrent_update(request, exc):
    return JSONResponse(status_code=409, content={'detail': 'This record changed while you were working. Refresh and try again.'})


@app.exception_handler(IntegrityError)
async def invalid_record(request, exc):
    logger.warning('Database constraint rejected an operation')
    return JSONResponse(status_code=409, content={'detail': 'This operation conflicts with an existing record. Refresh and try again.'})


@app.exception_handler(Exception)
async def unhandled_error(request, exc):
    logger.error('Unhandled API error', exc_info=exc)
    return JSONResponse(status_code=500, content={'detail': 'Something went wrong. Please try again or contact support.'})


@app.get('/api/health', response_model=HealthOut, tags=['Health'])
def health():
    try:
        with SessionLocal() as db:
            db.execute(text('SELECT 1'))
        return {'status': 'ok'}
    except Exception:
        return JSONResponse(status_code=503, content={'status': 'unavailable'})


for router in (auth.router, users.router, donations.router, ngos.router, pickups.router, pickups.volunteers_router):
    app.include_router(router, prefix='/api')

# Supporting modules share the same dependencies and transaction boundaries.
from app.routers import admin, support, uploads
for router in (support.router, admin.router, uploads.router):
    app.include_router(router, prefix='/api')
