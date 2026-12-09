"""Authenticated, purpose-scoped uploads with private document access."""

import logging
import re
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import and_, exists, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_user
from app.models import Complaint, Donation, DonationRequest, Upload, User
from app.schemas.support import UploadAccessOut, UploadOut
from app.services.storage import LocalStorage, VercelBlobStorage, get_storage, validate_upload
from app.services.workflow import audit, utcnow

router = APIRouter(prefix="/uploads", tags=["Uploads"])
logger = logging.getLogger(__name__)
PRIVATE_FILE_HEADERS = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox"}


@router.post("", response_model=UploadOut, status_code=201, summary="Upload a private image or NGO verification document")
def upload_file(file: UploadFile = File(...), purpose: Literal["FOOD_IMAGE", "VERIFICATION", "COMPLAINT"] = Form(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if purpose == "FOOD_IMAGE" and user.role != "DONOR":
        raise HTTPException(403, "Only donors may upload food images")
    if purpose == "VERIFICATION" and user.role != "NGO":
        raise HTTPException(403, "Only NGOs may upload verification documents")
    settings = get_settings()
    raw = file.file.read(settings.max_upload_bytes + 1)
    key, content_type, data = validate_upload(raw, file.filename or "upload", purpose, file.content_type)
    filename = re.sub(r"[^a-zA-Z0-9._-]", "_", Path((file.filename or "upload").replace("\\", "/")).name)[:120]
    try:
        storage = get_storage()
        storage.put(key, data, content_type)
    except Exception:
        logger.exception("Upload storage failed")
        raise HTTPException(503, "File storage is temporarily unavailable") from None
    upload = Upload(owner_id=user.id, purpose=purpose, storage_key=key, filename=filename, content_type=content_type, size_bytes=len(data))
    try:
        db.add(upload)
        db.flush()
        audit(db, user.id, "FILE_UPLOADED", "upload", upload.id, {"purpose": purpose, "size_bytes": len(data)})
        db.commit()
    except Exception:
        db.rollback()
        try:
            storage.delete(key)
        except Exception:
            logger.exception("Failed to clean up an uncommitted upload")
        raise
    db.refresh(upload)
    return {"id": upload.id, "url": f"/api/uploads/{upload.id}", "filename": upload.filename}


def authorized_upload(upload_id: str, user: User, db: Session) -> Upload:
    """Apply one visibility policy before file bytes or a signed URL can be issued."""
    upload = db.get(Upload, upload_id)
    if upload is None:
        raise HTTPException(404, "File not found")
    allowed = upload.owner_id == user.id or user.role == "ADMIN"
    if not allowed and upload.purpose == "FOOD_IMAGE":
        # An image can be reused on several donations. Authorize against any
        # visible donation instead of whichever database row happens to be first.
        fresh = and_(Donation.expires_at > utcnow(), Donation.pickup_end > utcnow())
        visible = [
            Donation.donor_id == user.id,
            Donation.ngo_id == user.id,
            Donation.volunteer_id == user.id,
            and_(Donation.status.in_(("AVAILABLE", "REQUESTED")), fresh),
        ]
        if user.role == "NGO":
            visible.append(exists().where(DonationRequest.donation_id == Donation.id, DonationRequest.ngo_id == user.id))
        if user.role == "VOLUNTEER":
            visible.append(and_(Donation.status == "ACCEPTED", Donation.ngo_confirmed.is_(True), fresh))
        allowed = db.scalar(select(Donation.id).where(Donation.image_id == upload.id, or_(*visible)).limit(1)) is not None
    if not allowed and upload.purpose == "COMPLAINT":
        complaint = db.scalar(select(Complaint).where(Complaint.image_id == upload.id, Complaint.reporter_id == user.id))
        allowed = complaint is not None
    if not allowed:
        raise HTTPException(404, "File not found")
    return upload


@router.get("/{upload_id}/access", response_model=UploadAccessOut, summary="Authorize a file download without a cross-origin redirect")
def file_access(upload_id: str, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    upload = authorized_upload(upload_id, user, db)
    response.headers.update(PRIVATE_FILE_HEADERS)
    try:
        storage = get_storage()
        if isinstance(storage, LocalStorage):
            if not storage.path(upload.storage_key).is_file():
                raise HTTPException(404, "File not found")
            return {"download_url": None, "filename": upload.filename}
        if isinstance(storage, VercelBlobStorage):
            if not storage.exists(upload.storage_key):
                raise HTTPException(404, "File not found")
            return {"download_url": None, "filename": upload.filename}
        url = storage.download_url(upload.storage_key, upload.filename, upload.content_type, upload.purpose == "VERIFICATION")
        return {"download_url": url, "filename": upload.filename}
    except HTTPException:
        raise
    except Exception:
        logger.exception("File access failed")
        raise HTTPException(503, "File storage is temporarily unavailable") from None


@router.get("/{upload_id}", summary="Retrieve an authorized file", responses={200: {"description": "File content"}, 307: {"description": "Short-lived private storage URL"}, 404: {"description": "File not found or not accessible"}})
def download_file(upload_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    upload = authorized_upload(upload_id, user, db)
    attachment = upload.purpose == "VERIFICATION"
    try:
        storage = get_storage()
        if isinstance(storage, LocalStorage):
            path = storage.path(upload.storage_key)
            if not path.is_file():
                raise HTTPException(404, "File not found")
            return FileResponse(path, media_type=upload.content_type, filename=upload.filename, content_disposition_type="attachment" if attachment else "inline", headers=PRIVATE_FILE_HEADERS)
        if isinstance(storage, VercelBlobStorage):
            if not storage.exists(upload.storage_key):
                raise HTTPException(404, "File not found")
            return Response(
                content=storage.read(upload.storage_key),
                media_type=upload.content_type,
                headers={**PRIVATE_FILE_HEADERS, "Content-Disposition": f'{"attachment" if attachment else "inline"}; filename="{upload.filename}"'},
            )
        url = storage.download_url(upload.storage_key, upload.filename, upload.content_type, attachment)
        return RedirectResponse(url, status_code=307, headers=PRIVATE_FILE_HEADERS)
    except HTTPException:
        raise
    except Exception:
        logger.exception("File retrieval failed")
        raise HTTPException(503, "File storage is temporarily unavailable") from None
