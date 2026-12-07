from datetime import datetime, timezone
from typing import Literal

from pydantic import Field, field_validator, model_validator

from app.schemas.auth import InputModel


class DonationCreate(InputModel):
    title: str = Field(min_length=3, max_length=180)
    category: str = Field(min_length=2, max_length=80)
    food_type: str = Field(default='Freshly prepared', min_length=2, max_length=80)
    quantity_kg: float = Field(gt=0, le=100000)
    servings: int = Field(ge=1, le=100000)
    prepared_at: datetime
    expires_at: datetime
    dietary_type: Literal['VEGETARIAN', 'NON_VEGETARIAN', 'VEGAN']
    description: str = Field(default='', max_length=5000)
    pickup_address: str = Field(min_length=5, max_length=1000)
    city: str = Field(min_length=2, max_length=100)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    pickup_start: datetime
    pickup_end: datetime
    image_id: str | None = Field(default=None, max_length=36)
    special_instructions: str = Field(default='', max_length=2000)
    allergens: list[str] = Field(default_factory=list, max_length=20)
    safety_confirmed: Literal[True]

    @field_validator('prepared_at', 'expires_at', 'pickup_start', 'pickup_end')
    @classmethod
    def timezone_required(cls, value):
        if value.tzinfo is None:
            raise ValueError('Date/time must include a timezone offset')
        return value.astimezone(timezone.utc)

    @field_validator('allergens')
    @classmethod
    def allergens_valid(cls, values):
        if any(not x.strip() or len(x) > 100 for x in values):
            raise ValueError('Each allergen must be between 1 and 100 characters')
        return list(dict.fromkeys(x.strip() for x in values))

    @model_validator(mode='after')
    def time_order(self):
        now = datetime.now(timezone.utc)
        if self.expires_at <= now:
            raise ValueError('Consume-before time must be in the future')
        if self.prepared_at > now:
            raise ValueError('Preparation time cannot be in the future')
        if not self.prepared_at < self.expires_at:
            raise ValueError('Consume-before time must follow preparation')
        if not self.prepared_at <= self.pickup_start < self.pickup_end <= self.expires_at:
            raise ValueError('Pickup window must follow preparation and end before expiry')
        if self.pickup_end <= now:
            raise ValueError('Pickup window must end in the future')
        return self


class DonationUpdate(InputModel):
    title: str | None = Field(default=None, min_length=3, max_length=180)
    category: str | None = Field(default=None, min_length=2, max_length=80)
    food_type: str | None = Field(default=None, min_length=2, max_length=80)
    quantity_kg: float | None = Field(default=None, gt=0, le=100000)
    servings: int | None = Field(default=None, ge=1, le=100000)
    prepared_at: datetime | None = None
    expires_at: datetime | None = None
    dietary_type: Literal['VEGETARIAN', 'NON_VEGETARIAN', 'VEGAN'] | None = None
    description: str | None = Field(default=None, max_length=5000)
    pickup_address: str | None = Field(default=None, min_length=5, max_length=1000)
    city: str | None = Field(default=None, min_length=2, max_length=100)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    pickup_start: datetime | None = None
    pickup_end: datetime | None = None
    image_id: str | None = Field(default=None, max_length=36)
    special_instructions: str | None = Field(default=None, max_length=2000)
    allergens: list[str] | None = Field(default=None, max_length=20)
    safety_confirmed: Literal[True] | None = None


class ReasonInput(InputModel):
    reason: str = Field(min_length=5, max_length=2000)


class RequestInput(InputModel):
    message: str = Field(default='', max_length=2000)


class AcceptInput(InputModel):
    request_id: str = Field(min_length=36, max_length=36)


class AssignInput(InputModel):
    volunteer_id: str = Field(min_length=36, max_length=36)


class TransitionInput(InputModel):
    status: Literal['VOLUNTEER_ACCEPTED', 'PICKED_UP', 'IN_TRANSIT', 'DELIVERED']
