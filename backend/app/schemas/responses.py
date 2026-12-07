"""Documented response contracts, including fields omitted for private locations."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

RoleName = Literal['DONOR', 'NGO', 'VOLUNTEER', 'ADMIN']
DonationStatus = Literal[
    'AVAILABLE', 'REQUESTED', 'ACCEPTED', 'VOLUNTEER_ASSIGNED',
    'VOLUNTEER_ACCEPTED', 'PICKED_UP', 'IN_TRANSIT', 'DELIVERED',
    'COMPLETED', 'CANCELLED', 'EXPIRED',
]


class ResponseModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserProfileOut(ResponseModel):
    """The authenticated account's profile, or an administrator-visible profile."""

    organization_name: str | None = None
    address: str | None = None
    city: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    registration_number: str | None = None
    contact_person: str | None = None
    district: str | None = None
    state: str | None = None
    pincode: str | None = None
    description: str | None = None
    required_categories: list[str] | None = None
    daily_capacity: int | None = None
    verification_status: Literal['PENDING', 'VERIFIED', 'REJECTED'] | None = None
    verification_document_id: str | None = None
    verification_reason: str | None = None
    verified_at: datetime | None = None
    vehicle_type: str | None = None
    availability: str | None = None
    service_area: str | None = None


class UserOut(ResponseModel):
    id: str
    name: str
    email: str
    phone: str
    role: RoleName
    is_active: bool
    created_at: datetime
    profile: UserProfileOut


class AuthOut(ResponseModel):
    access_token: str
    token_type: Literal['bearer']
    user: UserOut


class UserList(ResponseModel):
    items: list[UserOut]
    total: int


class UserPage(UserList):
    page: int
    page_size: int


class ParticipantProfileOut(ResponseModel):
    """Public identity, plus NGO destination only for authorized participants."""

    organization_name: str | None = None
    city: str | None = None
    verification_status: Literal['PENDING', 'VERIFIED', 'REJECTED'] | None = None
    vehicle_type: str | None = None
    address: str | None = Field(default=None, description='Receiving NGO destination; participants only')
    latitude: float | None = None
    longitude: float | None = None


class ParticipantOut(ResponseModel):
    id: str
    name: str
    role: RoleName
    profile: ParticipantProfileOut
    phone: str | None = Field(default=None, description='Omitted for unrelated viewers')


class DonationRequestOut(ResponseModel):
    id: str
    donation_id: str
    ngo_id: str
    message: str
    status: Literal['PENDING', 'ACCEPTED', 'REJECTED']
    created_at: datetime
    ngo: ParticipantOut | None = None


class PickupOut(ResponseModel):
    id: str
    donation_id: str
    volunteer_id: str | None
    status: str
    distance_km: float
    created_at: datetime
    accepted_at: datetime | None
    picked_up_at: datetime | None
    delivered_at: datetime | None
    completed_at: datetime | None
    cancel_reason: str | None


class DonationEventOut(ResponseModel):
    id: str
    action: str
    details: dict[str, Any]
    created_at: datetime


class MatchBreakdownOut(ResponseModel):
    distance: float
    category: float
    urgency: float
    quantity: float
    capacity: float


class DonationOut(ResponseModel):
    id: str
    donor_id: str
    ngo_id: str | None
    volunteer_id: str | None
    ngo_confirmed: bool
    title: str
    category: str
    food_type: str
    quantity_kg: float
    servings: int
    prepared_at: datetime
    expires_at: datetime
    dietary_type: Literal['VEGETARIAN', 'NON_VEGETARIAN', 'VEGAN']
    description: str
    city: str
    pickup_start: datetime
    pickup_end: datetime
    image_id: str | None
    image_url: str | None
    allergens: list[str]
    safety_confirmed: bool
    status: DonationStatus
    created_at: datetime
    updated_at: datetime
    donor: ParticipantOut
    ngo: ParticipantOut | None
    volunteer: ParticipantOut | None
    distance_km: float | None
    pickup_address: str | None = Field(default=None, description='Omitted unless the caller participates in this donation')
    latitude: float | None = None
    longitude: float | None = None
    special_instructions: str | None = None
    cancellation_reason: str | None = None
    match_score: int | None = Field(default=None, ge=0, le=100)
    match_breakdown: MatchBreakdownOut | None = None
    pickup: PickupOut | None = None
    requests: list[DonationRequestOut] | None = None
    events: list[DonationEventOut] | None = None


class DonationPage(ResponseModel):
    items: list[DonationOut]
    total: int
    page: int
    page_size: int


class MessageOut(ResponseModel):
    message: str


class HealthOut(ResponseModel):
    status: Literal['ok', 'unavailable']
