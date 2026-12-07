from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def now():
    return datetime.now(timezone.utc)


class IdentityMixin:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, nullable=False, index=True)


class Role(Base):
    __tablename__ = 'roles'
    name: Mapped[str] = mapped_column(String(16), primary_key=True)


class User(IdentityMixin, Base):
    __tablename__ = 'users'
    __table_args__ = (CheckConstraint("role IN ('DONOR','NGO','VOLUNTEER','ADMIN')", name='ck_user_role'),)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    phone: Mapped[str] = mapped_column(String(30), default='')
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(ForeignKey('roles.name'), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    donor_profile: Mapped['DonorProfile | None'] = relationship(back_populates='user', cascade='all, delete-orphan')
    ngo_profile: Mapped['NGOProfile | None'] = relationship(back_populates='user', cascade='all, delete-orphan')
    volunteer_profile: Mapped['VolunteerProfile | None'] = relationship(back_populates='user', cascade='all, delete-orphan')


class LocationMixin:
    address: Mapped[str] = mapped_column(Text, default='')
    city: Mapped[str] = mapped_column(String(100), default='', index=True)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)


class DonorProfile(LocationMixin, Base):
    __tablename__ = 'donor_profiles'
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    organization_name: Mapped[str] = mapped_column(String(180), default='')
    user: Mapped[User] = relationship(back_populates='donor_profile')


class NGOProfile(LocationMixin, Base):
    __tablename__ = 'ngo_profiles'
    __table_args__ = (
        CheckConstraint('daily_capacity > 0', name='ck_ngo_capacity'),
        CheckConstraint("verification_status IN ('PENDING','VERIFIED','REJECTED')", name='ck_ngo_verification'),
    )
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    organization_name: Mapped[str] = mapped_column(String(180))
    registration_number: Mapped[str] = mapped_column(String(100), unique=True)
    contact_person: Mapped[str] = mapped_column(String(120))
    district: Mapped[str] = mapped_column(String(100), default='')
    state: Mapped[str] = mapped_column(String(100), default='')
    pincode: Mapped[str] = mapped_column(String(12), default='')
    description: Mapped[str] = mapped_column(Text, default='')
    required_categories: Mapped[list] = mapped_column(JSON, default=list)
    daily_capacity: Mapped[int] = mapped_column(Integer, default=100)
    verification_status: Mapped[str] = mapped_column(String(20), default='PENDING', index=True)
    verification_document_id: Mapped[str | None] = mapped_column(ForeignKey('uploads.id'))
    verification_reason: Mapped[str | None] = mapped_column(Text)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user: Mapped[User] = relationship(back_populates='ngo_profile')


class VolunteerProfile(LocationMixin, Base):
    __tablename__ = 'volunteer_profiles'
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    district: Mapped[str] = mapped_column(String(100), default='')
    vehicle_type: Mapped[str] = mapped_column(String(50), default='Bicycle')
    availability: Mapped[str] = mapped_column(String(250), default='')
    service_area: Mapped[str] = mapped_column(String(180), default='')
    user: Mapped[User] = relationship(back_populates='volunteer_profile')


class FoodCategory(IdentityMixin, Base):
    __tablename__ = 'food_categories'
    name: Mapped[str] = mapped_column(String(80), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Upload(IdentityMixin, Base):
    __tablename__ = 'uploads'
    owner_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    purpose: Mapped[str] = mapped_column(String(30))
    storage_key: Mapped[str] = mapped_column(String(255), unique=True)
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)


class Donation(IdentityMixin, Base):
    __tablename__ = 'donations'
    __table_args__ = (
        CheckConstraint('quantity_kg > 0 AND servings > 0', name='ck_donation_quantity'),
        CheckConstraint('latitude >= -90 AND latitude <= 90 AND longitude >= -180 AND longitude <= 180', name='ck_donation_coordinates'),
        CheckConstraint("dietary_type IN ('VEGETARIAN','NON_VEGETARIAN','VEGAN')", name='ck_donation_dietary'),
        CheckConstraint("status IN ('AVAILABLE','REQUESTED','ACCEPTED','VOLUNTEER_ASSIGNED','VOLUNTEER_ACCEPTED','PICKED_UP','IN_TRANSIT','DELIVERED','COMPLETED','CANCELLED','EXPIRED')", name='ck_donation_status'),
        Index('ix_donation_discovery', 'status', 'expires_at', 'city'),
    )
    donor_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    ngo_id: Mapped[str | None] = mapped_column(ForeignKey('users.id'), index=True)
    volunteer_id: Mapped[str | None] = mapped_column(ForeignKey('users.id'), index=True)
    ngo_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    title: Mapped[str] = mapped_column(String(180), index=True)
    category: Mapped[str] = mapped_column(ForeignKey('food_categories.name', onupdate='CASCADE'), index=True)
    food_type: Mapped[str] = mapped_column(String(80), default='Freshly prepared')
    quantity_kg: Mapped[float] = mapped_column(Float)
    servings: Mapped[int] = mapped_column(Integer)
    prepared_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    dietary_type: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(Text, default='')
    pickup_address: Mapped[str] = mapped_column(Text)
    city: Mapped[str] = mapped_column(String(100), index=True)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    pickup_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    pickup_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    image_id: Mapped[str | None] = mapped_column(ForeignKey('uploads.id'))
    special_instructions: Mapped[str] = mapped_column(Text, default='')
    allergens: Mapped[list] = mapped_column(JSON, default=list)
    safety_confirmed: Mapped[bool] = mapped_column(Boolean)
    status: Mapped[str] = mapped_column(String(30), default='AVAILABLE', index=True)
    cancellation_reason: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    donor: Mapped[User] = relationship(foreign_keys=[donor_id])
    ngo: Mapped[User | None] = relationship(foreign_keys=[ngo_id])
    volunteer: Mapped[User | None] = relationship(foreign_keys=[volunteer_id])
    requests: Mapped[list['DonationRequest']] = relationship(back_populates='donation', cascade='all, delete-orphan')
    pickup: Mapped['Pickup | None'] = relationship(back_populates='donation', cascade='all, delete-orphan')
    __mapper_args__ = {'version_id_col': version}


class DonationRequest(IdentityMixin, Base):
    __tablename__ = 'donation_requests'
    __table_args__ = (UniqueConstraint('donation_id', 'ngo_id', name='uq_donation_ngo_request'),)
    donation_id: Mapped[str] = mapped_column(ForeignKey('donations.id', ondelete='CASCADE'), index=True)
    ngo_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    message: Mapped[str] = mapped_column(Text, default='')
    status: Mapped[str] = mapped_column(String(20), default='PENDING')
    donation: Mapped[Donation] = relationship(back_populates='requests')
    ngo: Mapped[User] = relationship(foreign_keys=[ngo_id])


class Pickup(IdentityMixin, Base):
    __tablename__ = 'pickups'
    donation_id: Mapped[str] = mapped_column(ForeignKey('donations.id', ondelete='CASCADE'), unique=True)
    volunteer_id: Mapped[str | None] = mapped_column(ForeignKey('users.id'), index=True)
    status: Mapped[str] = mapped_column(String(30), default='AVAILABLE', index=True)
    distance_km: Mapped[float] = mapped_column(Float, default=0)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    picked_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    donation: Mapped[Donation] = relationship(back_populates='pickup')
    volunteer: Mapped[User | None] = relationship(foreign_keys=[volunteer_id])


class Notification(IdentityMixin, Base):
    __tablename__ = 'notifications'
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    title: Mapped[str] = mapped_column(String(180))
    message: Mapped[str] = mapped_column(Text)
    notification_type: Mapped[str] = mapped_column(String(30), default='DONATION')
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True)


class Review(IdentityMixin, Base):
    __tablename__ = 'reviews'
    __table_args__ = (UniqueConstraint('donation_id', 'reviewer_id', name='uq_review_once'), CheckConstraint('rating >= 1 AND rating <= 5', name='ck_review_rating'))
    donation_id: Mapped[str] = mapped_column(ForeignKey('donations.id'), index=True)
    reviewer_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    target_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    rating: Mapped[int] = mapped_column(Integer)
    comment: Mapped[str] = mapped_column(Text, default='')


class Complaint(IdentityMixin, Base):
    __tablename__ = 'complaints'
    reporter_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    donation_id: Mapped[str | None] = mapped_column(ForeignKey('donations.id'), index=True)
    category: Mapped[str] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(Text)
    image_id: Mapped[str | None] = mapped_column(ForeignKey('uploads.id'))
    status: Mapped[str] = mapped_column(String(20), default='OPEN', index=True)
    admin_response: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class AuditLog(IdentityMixin, Base):
    __tablename__ = 'audit_logs'
    actor_id: Mapped[str | None] = mapped_column(ForeignKey('users.id'), index=True)
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str] = mapped_column(String(36), index=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)


class RevokedToken(Base):
    __tablename__ = 'revoked_tokens'
    jti: Mapped[str] = mapped_column(String(36), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
