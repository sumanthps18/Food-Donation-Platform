"""Participant notifications, measured impact, ratings, complaints and dashboards."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, case, distinct, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Complaint, Donation, DonationRequest, FoodCategory, NGOProfile, Notification, Pickup, Review, Upload, User
from app.schemas.support import CategoryOut, ComplaintCreate, ComplaintOut, ComplaintPage, DashboardOut, ImpactOut, MessageOut, NotificationOut, NotificationPage, RatingSummaryOut, ReviewCreate, ReviewOut, ReviewPage
from app.services.serializers import donation_dict
from app.services.workflow import audit, expire_donations, notify, utcnow

router = APIRouter(tags=["Community and reporting"])
TERMINAL = ("COMPLETED", "CANCELLED", "EXPIRED")


def participant(donation: Donation, user: User) -> bool:
    return user.role == "ADMIN" or user.id in (donation.donor_id, donation.ngo_id, donation.volunteer_id)


def donation_or_404(db: Session, donation_id: str) -> Donation:
    donation = db.get(Donation, donation_id)
    if donation is None:
        raise HTTPException(404, "Donation not found")
    return donation


def owned_upload(db: Session, upload_id: str | None, user: User, purpose: str) -> None:
    if upload_id:
        upload = db.get(Upload, upload_id)
        if upload is None or upload.owner_id != user.id or upload.purpose != purpose:
            raise HTTPException(400, "Use an attachment uploaded by you for this purpose")


def count(db: Session, model, *conditions) -> int:
    return int(db.scalar(select(func.count()).select_from(model).where(*conditions)) or 0)


@router.get("/categories", response_model=list[CategoryOut], summary="List active food categories")
def categories(db: Session = Depends(get_db)):
    return db.scalars(select(FoodCategory).where(FoodCategory.is_active.is_(True)).order_by(FoodCategory.name)).all()


@router.get("/notifications", response_model=NotificationPage, summary="Read your notification inbox")
def notifications(page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    condition = Notification.user_id == user.id
    items = db.scalars(select(Notification).where(condition).order_by(Notification.created_at.desc(), Notification.id).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": items, "total": count(db, Notification, condition), "unread_count": count(db, Notification, condition, Notification.is_read.is_(False)), "page": page, "page_size": page_size}


@router.post("/notifications/read-all", response_model=MessageOut)
def read_all_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False)).values(is_read=True))
    db.commit()
    return {"message": "All notifications marked as read"}


@router.patch("/notifications/{notification_id}/read", response_model=NotificationOut)
def read_notification(notification_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notification = db.scalar(select(Notification).where(Notification.id == notification_id, Notification.user_id == user.id))
    if notification is None:
        raise HTTPException(404, "Notification not found")
    notification.is_read = True
    db.commit()
    db.refresh(notification)
    return notification


@router.get("/impact", response_model=ImpactOut, summary="Measured impact from completed donations")
def impact(db: Session = Depends(get_db)):
    completed = Donation.status == "COMPLETED"
    meals, weight, ngos = db.execute(select(func.coalesce(func.sum(Donation.servings), 0), func.coalesce(func.sum(Donation.quantity_kg), 0), func.count(distinct(Donation.ngo_id))).where(completed)).one()
    completed_pickups = db.scalar(select(func.count(Pickup.id)).join(Donation, Donation.id == Pickup.donation_id).where(completed)) or 0
    return {"total_donations": count(db, Donation), "meals_donated": int(meals), "food_distributed_kg": round(float(weight), 2), "completed_pickups": completed_pickups, "ngos_helped": ngos, "volunteers": count(db, User, User.role == "VOLUNTEER", User.is_active.is_(True)), "food_waste_prevented_kg": round(float(weight), 2)}


def scope_for(user: User):
    if user.role == "DONOR":
        return Donation.donor_id == user.id
    if user.role == "NGO":
        return Donation.ngo_id == user.id
    if user.role == "VOLUNTEER":
        return Donation.volunteer_id == user.id
    return True


@router.get("/dashboard", response_model=DashboardOut, response_model_exclude_unset=True, summary="Role-scoped statistics and chart series")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    expire_donations(db)
    db.commit()
    scope = scope_for(user)
    completed = and_(scope, Donation.status == "COMPLETED")
    available = and_(Donation.status.in_(("AVAILABLE", "REQUESTED")), Donation.expires_at > utcnow(), Donation.pickup_end > utcnow())
    eligible_ngos = select(User.id).join(NGOProfile, NGOProfile.user_id == User.id).where(User.is_active.is_(True), NGOProfile.verification_status == "VERIFIED")
    available_pickup = and_(Donation.status == "ACCEPTED", Donation.expires_at > utcnow(), Donation.pickup_end > utcnow(), Donation.ngo_confirmed.is_(True), Donation.ngo_id.in_(eligible_ngos))
    totals = db.execute(select(func.coalesce(func.sum(Donation.servings), 0), func.coalesce(func.sum(Donation.quantity_kg), 0)).where(completed)).one()
    pickup_scope = select(Pickup).join(Donation, Pickup.donation_id == Donation.id).where(scope)
    distance = db.scalar(select(func.coalesce(func.sum(Pickup.distance_km), 0)).join(Donation, Pickup.donation_id == Donation.id).where(completed)) or 0
    stats = {
        "total_donations": count(db, Donation, scope),
        "active_donations": count(db, Donation, scope, Donation.status.notin_(TERMINAL)),
        "completed_donations": count(db, Donation, completed),
        "expired_donations": count(db, Donation, scope, Donation.status == "EXPIRED"),
        "meals_donated": int(totals[0]),
        "food_distributed_kg": round(float(totals[1]), 2),
        "available_donations": count(db, Donation, available),
        "requested_donations": count(db, Donation, scope, Donation.status == "REQUESTED"),
        "accepted_donations": count(db, Donation, scope, Donation.status.in_(("ACCEPTED", "VOLUNTEER_ASSIGNED", "VOLUNTEER_ACCEPTED", "PICKED_UP", "IN_TRANSIT", "DELIVERED"))),
        "meals_received": int(totals[0]) if user.role in ("NGO", "ADMIN") else 0,
        "available_pickups": count(db, Donation, available_pickup),
        "completed_pickups": int(db.scalar(select(func.count()).select_from(pickup_scope.where(Donation.status == "COMPLETED").subquery())) or 0),
        "total_distance_km": round(float(distance), 2),
        "total_pickups": int(db.scalar(select(func.count()).select_from(pickup_scope.subquery())) or 0),
    }
    if user.role == "NGO":
        stats["requested_donations"] = count(db, DonationRequest, DonationRequest.ngo_id == user.id, DonationRequest.status == "PENDING")
    if user.role == "ADMIN":
        stats.update({"total_users": count(db, User), "total_donors": count(db, User, User.role == "DONOR"), "total_ngos": count(db, User, User.role == "NGO"), "total_volunteers": count(db, User, User.role == "VOLUNTEER"), "pending_verifications": count(db, NGOProfile, NGOProfile.verification_status == "PENDING")})

    now = utcnow()
    month_keys = []
    for offset in range(5, -1, -1):
        number = now.year * 12 + now.month - 1 - offset
        month_keys.append((number // 12, number % 12 + 1))
    first_year, first_month = month_keys[0]
    since = datetime(first_year, first_month, 1, tzinfo=timezone.utc)
    monthly_rows = db.execute(select(func.extract("year", Donation.created_at), func.extract("month", Donation.created_at), func.count(Donation.id), func.sum(case((Donation.status == "COMPLETED", 1), else_=0)), func.sum(case((Donation.status == "CANCELLED", 1), else_=0))).where(scope, Donation.created_at >= since).group_by(func.extract("year", Donation.created_at), func.extract("month", Donation.created_at))).all()
    months = {(int(y), int(m)): (int(n), int(c), int(x)) for y, m, n, c, x in monthly_rows}
    monthly = []
    for year, month in month_keys:
        total, delivered, cancelled = months.get((year, month), (0, 0, 0))
        monthly.append({"label": datetime(year, month, 1).strftime("%b %Y"), "value": total, "completed": delivered, "cancelled": cancelled})
    category_rows = db.execute(select(Donation.category, func.count(Donation.id)).where(scope).group_by(Donation.category).order_by(func.count(Donation.id).desc())).all()
    location_rows = db.execute(select(Donation.city, func.count(Donation.id)).where(scope).group_by(Donation.city).order_by(func.count(Donation.id).desc()).limit(10)).all()
    activity_rows = db.execute(select(User.name, func.count(Donation.id)).join(Donation, Donation.volunteer_id == User.id).where(completed).group_by(User.id, User.name).order_by(func.count(Donation.id).desc()).limit(10)).all()
    recent = db.scalars(select(Donation).where(scope).order_by(Donation.created_at.desc()).limit(6)).all()
    return {"stats": stats, "monthly": monthly, "categories": [{"label": label, "value": value} for label, value in category_rows], "locations": [{"label": label, "value": value} for label, value in location_rows], "volunteers": [{"label": label, "value": value} for label, value in activity_rows], "recent_donations": [donation_dict(d, user) for d in recent]}


@router.get("/reviews", response_model=ReviewPage)
def reviews(donation_id: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if donation_id:
        donation = donation_or_404(db, donation_id)
        if not participant(donation, user):
            raise HTTPException(403, "Only donation participants can view transaction reviews")
        condition = Review.donation_id == donation_id
    else:
        condition = True if user.role == "ADMIN" else or_(Review.reviewer_id == user.id, Review.target_id == user.id)
    items = db.scalars(select(Review).where(condition).order_by(Review.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    average = db.scalar(select(func.avg(Review.rating)).where(condition))
    return {"items": items, "total": count(db, Review, condition), "average_rating": round(float(average), 2) if average is not None else None, "page": page, "page_size": page_size}


@router.get("/reviews/summary/{user_id}", response_model=RatingSummaryOut, summary="Average rating without exposing review text")
def rating_summary(user_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if db.get(User, user_id) is None:
        raise HTTPException(404, "User not found")
    total, average = db.execute(select(func.count(Review.id), func.avg(Review.rating)).where(Review.target_id == user_id)).one()
    return {"user_id": user_id, "total": total, "average_rating": round(float(average), 2) if average is not None else None}


@router.post("/reviews", response_model=ReviewOut, status_code=201)
def create_review(body: ReviewCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    donation = donation_or_404(db, body.donation_id)
    if donation.status != "COMPLETED":
        raise HTTPException(409, "Reviews are available only after a completed donation")
    if user.role == "DONOR" and donation.donor_id == user.id:
        target_id = donation.ngo_id
    elif user.role == "NGO" and donation.ngo_id == user.id:
        target_id = donation.volunteer_id
    else:
        raise HTTPException(403, "Only the donor or receiving NGO can review this donation")
    if not target_id:
        raise HTTPException(409, "This donation has no eligible review recipient")
    if db.scalar(select(Review.id).where(Review.donation_id == donation.id, Review.reviewer_id == user.id)):
        raise HTTPException(409, "You have already reviewed this donation")
    review = Review(donation_id=donation.id, reviewer_id=user.id, target_id=target_id, rating=body.rating, comment=body.comment or "")
    db.add(review)
    notify(db, target_id, "A new review", "A completed donation has received a review.", "REVIEW")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "You have already reviewed this donation") from None
    db.refresh(review)
    return review


@router.get("/complaints", response_model=ComplaintPage)
def complaints(page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    condition = Complaint.reporter_id == user.id
    return {"items": db.scalars(select(Complaint).where(condition).order_by(Complaint.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all(), "total": count(db, Complaint, condition), "page": page, "page_size": page_size}


@router.post("/complaints", response_model=ComplaintOut, status_code=201)
def create_complaint(body: ComplaintCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.donation_id:
        donation = donation_or_404(db, body.donation_id)
        requested = user.role == "NGO" and db.scalar(select(DonationRequest.id).where(DonationRequest.donation_id == donation.id, DonationRequest.ngo_id == user.id))
        if not participant(donation, user) and not requested:
            raise HTTPException(403, "You can report only donations you have participated in or requested")
    owned_upload(db, body.image_id, user, "COMPLAINT")
    complaint = Complaint(reporter_id=user.id, **body.model_dump(), status="OPEN")
    db.add(complaint)
    db.flush()
    audit(db, user.id, "COMPLAINT_CREATED", "complaint", complaint.id)
    admins = db.scalars(select(User.id).where(User.role == "ADMIN", User.is_active.is_(True))).all()
    for admin_id in admins:
        notify(db, admin_id, "New community report", "A complaint is waiting for review.", "COMPLAINT")
    db.commit()
    db.refresh(complaint)
    return complaint
