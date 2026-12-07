"""Audited administration with server-enforced administrator permissions."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_roles
from app.models import AuditLog, Complaint, Donation, FoodCategory, NGOProfile, Pickup, Upload, User
from app.schemas.responses import DonationOut, UserOut, UserPage
from app.schemas.support import AuditLogPage, CategoryCreate, CategoryOut, CategoryUpdate, ComplaintOut, ComplaintPage, ComplaintUpdate, StrictModel, UserStatusUpdate, VerificationUpdate
from app.services.serializers import donation_dict, simple_dict, user_dict
from app.services.workflow import audit, ensure_fresh, get_locked_donation, notify, transition, utcnow

router = APIRouter(prefix="/admin", tags=["Administration"])
Admin = Depends(require_roles("ADMIN"))


class NGOAssignment(StrictModel):
    ngo_id: str = Field(min_length=1, max_length=36)


def page_users(db: Session, conditions: list, page: int, page_size: int):
    query = select(User).where(*conditions)
    total = db.scalar(select(func.count()).select_from(User).where(*conditions)) or 0
    users = db.scalars(query.order_by(User.created_at.desc(), User.id).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [user_dict(u) for u in users], "total": total, "page": page, "page_size": page_size}


@router.get("/users", response_model=UserPage, response_model_exclude_unset=True)
def users(role: Literal["DONOR", "NGO", "VOLUNTEER", "ADMIN"] | None = None, q: str | None = Query(None, max_length=200), page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100), user: User = Admin, db: Session = Depends(get_db)):
    conditions = []
    if role:
        conditions.append(User.role == role)
    if q:
        term = f"%{q.replace('%', '').replace('_', '')}%"
        conditions.append(User.name.ilike(term) | User.email.ilike(term))
    return page_users(db, conditions, page, page_size)


@router.patch("/users/{user_id}", response_model=UserOut, response_model_exclude_unset=True, summary="Suspend or reactivate an account")
def change_user_status(user_id: str, body: UserStatusUpdate, user: User = Admin, db: Session = Depends(get_db)):
    target = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if target is None:
        raise HTTPException(404, "User not found")
    if target.id == user.id and not body.is_active:
        raise HTTPException(409, "You cannot suspend your own administrator account")
    if target.role == "ADMIN" and not body.is_active:
        raise HTTPException(409, "Administrator accounts must be managed through the administrator command")
    if target.is_active == body.is_active:
        return user_dict(target)
    target.is_active = body.is_active
    audit(db, user.id, "USER_REACTIVATED" if body.is_active else "USER_SUSPENDED", "user", target.id)
    notify(db, target.id, "Account status updated", "Your account is active." if body.is_active else "Your account has been suspended. Contact the platform administrator.", "ACCOUNT")
    db.commit()
    db.refresh(target)
    return user_dict(target)


@router.get("/ngos", response_model=UserPage, response_model_exclude_unset=True)
def ngos(verification_status: Literal["PENDING", "VERIFIED", "REJECTED"] | None = None, page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100), user: User = Admin, db: Session = Depends(get_db)):
    conditions = [User.role == "NGO"]
    if verification_status:
        conditions.append(User.id.in_(select(NGOProfile.user_id).where(NGOProfile.verification_status == verification_status)))
    return page_users(db, conditions, page, page_size)


@router.post("/ngos/{user_id}/verify", response_model=UserOut, response_model_exclude_unset=True, summary="Approve or reject a submitted NGO verification")
def verify_ngo(user_id: str, body: VerificationUpdate, user: User = Admin, db: Session = Depends(get_db)):
    target = db.scalar(select(User).where(User.id == user_id, User.role == "NGO").with_for_update())
    if target is None or target.ngo_profile is None:
        raise HTTPException(404, "NGO not found")
    profile = target.ngo_profile
    if body.status == "VERIFIED":
        document = db.get(Upload, profile.verification_document_id) if profile.verification_document_id else None
        if document is None or document.owner_id != target.id or document.purpose != "VERIFICATION":
            raise HTTPException(409, "The NGO must upload a verification document before approval")
        if not target.is_active:
            raise HTTPException(409, "Reactivate the NGO account before approving it")
    elif not body.reason or len(body.reason.strip()) < 3:
        raise HTTPException(422, "A rejection reason is required")
    profile.verification_status = body.status
    profile.verification_reason = body.reason
    profile.verified_at = utcnow() if body.status == "VERIFIED" else None
    audit(db, user.id, "NGO_" + body.status, "user", target.id, {"reason": body.reason})
    message = "Your NGO is verified. You can now request food donations." if body.status == "VERIFIED" else f"Your verification was rejected: {body.reason}"
    notify(db, target.id, "NGO verification updated", message, "VERIFICATION")
    db.commit()
    db.refresh(target)
    return user_dict(target)


@router.post("/donations/{donation_id}/assign-ngo", response_model=DonationOut, response_model_exclude_unset=True, summary="Offer an available donation to a verified NGO")
def assign_ngo(donation_id: str, body: NGOAssignment, user: User = Admin, db: Session = Depends(get_db)):
    donation = get_locked_donation(db, donation_id)
    ensure_fresh(donation)
    if donation.status not in {"AVAILABLE", "REQUESTED"}:
        raise HTTPException(409, "Only available donations can be assigned to an NGO")
    target = db.scalar(select(User).where(User.id == body.ngo_id, User.role == "NGO", User.is_active.is_(True)))
    if target is None or target.ngo_profile is None or target.ngo_profile.verification_status != "VERIFIED":
        raise HTTPException(409, "Choose an active verified NGO")
    donation.ngo_id = target.id
    donation.ngo = target
    donation.ngo_confirmed = False
    for request in donation.requests:
        if request.ngo_id == target.id:
            request.status = "ACCEPTED"
        else:
            if request.status == "PENDING":
                notify(db, request.ngo_id, "Donation matched elsewhere", f'"{donation.title}" has been assigned to another NGO.')
            request.status = "REJECTED"
    if donation.pickup is None:
        donation.pickup = Pickup(status="AVAILABLE")
    transition(db, donation, "ACCEPTED", user.id, "Administrator offered donation; NGO confirmation required")
    notify(db, target.id, "A donation is waiting for your confirmation", f'Please accept or reject "{donation.title}" before a volunteer can collect it.', "DONATION")
    audit(db, user.id, "NGO_ASSIGNED", "donation", donation.id, {"ngo_id": target.id})
    db.commit()
    db.refresh(donation)
    return donation_dict(donation, user, detail=True)


@router.get("/complaints", response_model=ComplaintPage)
def complaints(status: Literal["OPEN", "UNDER_REVIEW", "RESOLVED", "REJECTED"] | None = None, page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100), user: User = Admin, db: Session = Depends(get_db)):
    conditions = [Complaint.status == status] if status else []
    total = db.scalar(select(func.count()).select_from(Complaint).where(*conditions)) or 0
    items = db.scalars(select(Complaint).where(*conditions).order_by(Complaint.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.patch("/complaints/{complaint_id}", response_model=ComplaintOut)
def resolve_complaint(complaint_id: str, body: ComplaintUpdate, user: User = Admin, db: Session = Depends(get_db)):
    complaint = db.scalar(select(Complaint).where(Complaint.id == complaint_id).with_for_update())
    if complaint is None:
        raise HTTPException(404, "Complaint not found")
    transitions = {"OPEN": {"UNDER_REVIEW", "RESOLVED", "REJECTED"}, "UNDER_REVIEW": {"RESOLVED", "REJECTED"}, "RESOLVED": set(), "REJECTED": set()}
    if body.status != complaint.status and body.status not in transitions[complaint.status]:
        raise HTTPException(409, "Invalid complaint status transition")
    previous = complaint.status
    complaint.status = body.status
    complaint.admin_response = body.admin_response
    audit(db, user.id, "COMPLAINT_UPDATED", "complaint", complaint.id, {"previous_status": previous, "status": body.status})
    notify(db, complaint.reporter_id, "Your report has an update", body.admin_response, "COMPLAINT")
    db.commit()
    db.refresh(complaint)
    return complaint


@router.get("/categories", response_model=list[CategoryOut])
def categories(user: User = Admin, db: Session = Depends(get_db)):
    return db.scalars(select(FoodCategory).order_by(FoodCategory.name)).all()


@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(body: CategoryCreate, user: User = Admin, db: Session = Depends(get_db)):
    if db.scalar(select(FoodCategory.id).where(func.lower(FoodCategory.name) == body.name.lower())):
        raise HTTPException(409, "A category with this name already exists")
    category = FoodCategory(name=body.name, is_active=True)
    db.add(category)
    try:
        db.flush()
        audit(db, user.id, "CATEGORY_CREATED", "category", category.id, {"name": category.name})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A category with this name already exists") from None
    db.refresh(category)
    return category


@router.patch("/categories/{category_id}", response_model=CategoryOut)
def update_category(category_id: str, body: CategoryUpdate, user: User = Admin, db: Session = Depends(get_db)):
    category = db.scalar(select(FoodCategory).where(FoodCategory.id == category_id).with_for_update())
    if category is None:
        raise HTTPException(404, "Category not found")
    values = body.model_dump(exclude_none=True)
    if not values:
        raise HTTPException(422, "Provide a category name or active status")
    if body.name and body.name != category.name:
        if db.scalar(select(FoodCategory.id).where(func.lower(FoodCategory.name) == body.name.lower(), FoodCategory.id != category.id)):
            raise HTTPException(409, "A category with this name already exists")
        if db.scalar(select(Donation.id).where(Donation.category == category.name).limit(1)):
            raise HTTPException(409, "A category used by donations cannot be renamed; deactivate it and add a new category")
    for key, value in values.items():
        setattr(category, key, value)
    audit(db, user.id, "CATEGORY_UPDATED", "category", category.id, values)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This category change conflicts with an existing record") from None
    db.refresh(category)
    return category


@router.get("/audit-logs", response_model=AuditLogPage)
def audit_logs(page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100), user: User = Admin, db: Session = Depends(get_db)):
    total = db.scalar(select(func.count()).select_from(AuditLog)) or 0
    records = db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [simple_dict(record) for record in records], "total": total, "page": page, "page_size": page_size}
