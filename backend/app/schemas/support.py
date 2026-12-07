"""Request and response contracts for reporting and administration."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.responses import DonationOut


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ReviewCreate(StrictModel):
    donation_id: str = Field(min_length=1, max_length=36)
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    donation_id: str
    reviewer_id: str
    target_id: str
    rating: int
    comment: str | None = None
    created_at: datetime


ComplaintCategory = Literal["FOOD_QUALITY", "PICKUP_ISSUE", "VOLUNTEER_ISSUE", "NGO_ISSUE", "DONOR_ISSUE", "FAKE_DONATION", "OTHER"]
ComplaintStatus = Literal["OPEN", "UNDER_REVIEW", "RESOLVED", "REJECTED"]


class ComplaintCreate(StrictModel):
    category: ComplaintCategory
    description: str = Field(min_length=10, max_length=5000)
    donation_id: str | None = Field(default=None, max_length=36)
    image_id: str | None = Field(default=None, max_length=36)


class ComplaintUpdate(StrictModel):
    status: ComplaintStatus
    admin_response: str = Field(min_length=3, max_length=5000)


class ComplaintOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    reporter_id: str
    donation_id: str | None = None
    category: str
    description: str
    image_id: str | None = None
    status: str
    admin_response: str | None = None
    created_at: datetime


class VerificationUpdate(StrictModel):
    status: Literal["VERIFIED", "REJECTED"]
    reason: str | None = Field(default=None, max_length=2000)


class UserStatusUpdate(StrictModel):
    is_active: bool


class CategoryCreate(StrictModel):
    name: str = Field(min_length=2, max_length=80)


class CategoryUpdate(StrictModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    is_active: bool | None = None


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    is_active: bool


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    user_id: str
    title: str
    message: str
    notification_type: str
    is_read: bool
    created_at: datetime


class NotificationPage(BaseModel):
    items: list[NotificationOut]
    total: int
    unread_count: int
    page: int
    page_size: int


class ReviewPage(BaseModel):
    items: list[ReviewOut]
    total: int
    average_rating: float | None = None
    page: int
    page_size: int


class RatingSummaryOut(BaseModel):
    user_id: str
    total: int
    average_rating: float | None = None


class ComplaintPage(BaseModel):
    items: list[ComplaintOut]
    total: int
    page: int
    page_size: int


class ImpactOut(BaseModel):
    total_donations: int
    meals_donated: int
    food_distributed_kg: float
    completed_pickups: int
    ngos_helped: int
    volunteers: int
    food_waste_prevented_kg: float


class ChartPoint(BaseModel):
    label: str
    value: float
    completed: int | None = None
    cancelled: int | None = None


class DashboardOut(BaseModel):
    stats: dict[str, int | float]
    monthly: list[ChartPoint]
    categories: list[ChartPoint]
    locations: list[ChartPoint]
    volunteers: list[ChartPoint]
    recent_donations: list[DonationOut]


class AuditLogOut(BaseModel):
    id: str
    actor_id: str | None
    action: str
    entity_type: str
    entity_id: str
    details: dict[str, Any]
    created_at: datetime


class AuditLogPage(BaseModel):
    items: list[AuditLogOut]
    total: int
    page: int
    page_size: int


class UploadOut(BaseModel):
    id: str
    url: str
    filename: str


class UploadAccessOut(BaseModel):
    download_url: str | None
    filename: str


class MessageOut(BaseModel):
    message: str
