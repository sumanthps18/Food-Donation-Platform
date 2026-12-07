from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator


# Spaces are meaningful password characters, even when other form text is trimmed.
Password = Annotated[str, StringConstraints(strip_whitespace=False)]


class InputModel(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class LocationInput(InputModel):
    address: str = Field(default='', max_length=1000)
    city: str = Field(default='', max_length=100)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode='after')
    def coordinates_together(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError('Provide both latitude and longitude')
        return self


class DonorProfileInput(LocationInput):
    organization_name: str = Field(default='', max_length=180)


class NGOProfileInput(LocationInput):
    organization_name: str = Field(min_length=2, max_length=180)
    registration_number: str = Field(min_length=2, max_length=100)
    contact_person: str = Field(min_length=2, max_length=120)
    address: str = Field(min_length=5, max_length=1000)
    city: str = Field(min_length=2, max_length=100)
    district: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    pincode: str = Field(min_length=4, max_length=12)
    description: str = Field(default='', max_length=3000)
    required_categories: list[str] = Field(default_factory=list, max_length=20)
    daily_capacity: int = Field(ge=1, le=100000)
    verification_document_id: str | None = Field(default=None, max_length=36)


class VolunteerProfileInput(LocationInput):
    address: str = Field(min_length=5, max_length=1000)
    city: str = Field(min_length=2, max_length=100)
    district: str = Field(min_length=2, max_length=100)
    vehicle_type: str = Field(min_length=2, max_length=50)
    availability: str = Field(min_length=2, max_length=250)
    service_area: str = Field(min_length=2, max_length=180)


PROFILE_SCHEMAS = {'DONOR': DonorProfileInput, 'NGO': NGOProfileInput, 'VOLUNTEER': VolunteerProfileInput}


class RegisterInput(InputModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: Password = Field(min_length=10, max_length=128)
    phone: str = Field(min_length=6, max_length=30)
    role: Literal['DONOR', 'NGO', 'VOLUNTEER']
    profile: dict = Field(default_factory=dict)

    @model_validator(mode='after')
    def validate_profile(self):
        self.profile = PROFILE_SCHEMAS[self.role].model_validate(self.profile).model_dump()
        if self.profile.get('verification_document_id'):
            raise ValueError('Upload your verification document after registration from your profile')
        return self


class LoginInput(InputModel):
    email: EmailStr
    password: Password = Field(min_length=1, max_length=128)


class UserUpdate(InputModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, min_length=6, max_length=30)
    profile: dict | None = None
