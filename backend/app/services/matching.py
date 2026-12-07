from datetime import timedelta
from math import asin, cos, radians, sin, sqrt

from sqlalchemy import case, func, literal

from app.models import Donation
from app.services.workflow import as_utc, utcnow


def distance_km(lat1, lon1, lat2, lon2):
    if any(x is None for x in (lat1, lon1, lat2, lon2)):
        return None
    lat1, lon1, lat2, lon2 = map(radians, (lat1, lon1, lat2, lon2))
    value = sin((lat2-lat1)/2)**2 + cos(lat1)*cos(lat2)*sin((lon2-lon1)/2)**2
    return round(6371.0088 * 2 * asin(min(1, sqrt(value))), 1)


def distance_expression(profile):
    """Haversine distance in SQL so filtering and pagination stay in the database."""
    if profile is None or profile.latitude is None or profile.longitude is None:
        return None
    latitude = func.radians(Donation.latitude)
    longitude = func.radians(Donation.longitude)
    origin_latitude = radians(profile.latitude)
    origin_longitude = radians(profile.longitude)
    latitude_sine = func.sin((latitude - origin_latitude) / 2)
    longitude_sine = func.sin((longitude - origin_longitude) / 2)
    value = latitude_sine * latitude_sine + func.cos(latitude) * cos(origin_latitude) * longitude_sine * longitude_sine
    # Floating-point noise at antipodal coordinates must not exceed asin's domain.
    bounded = case((value > 1, 1.0), (value < 0, 0.0), else_=value)
    distance = 12742.0176 * func.asin(func.sqrt(bounded))
    return func.round(distance * 10) / 10.0


def score_expression(profile, now=None):
    """The same weighted matching rules, evaluated before LIMIT/OFFSET."""
    now = now or utcnow()
    distance = distance_expression(profile)
    distance_score = literal(0.0) if distance is None else case(
        (distance < 20, 30.0 - distance * 1.5), else_=0.0,
    )
    category_score = case(
        (Donation.category.in_(profile.required_categories), 25), else_=0,
    ) if profile.required_categories else literal(10)
    urgency = case(
        (Donation.expires_at <= now + timedelta(hours=2), 20),
        (Donation.expires_at <= now + timedelta(hours=6), 15), else_=8,
    )
    capacity = profile.daily_capacity
    quantity = case(
        (Donation.servings <= capacity, 20.0 * Donation.servings / capacity),
        else_=20.0 * capacity / Donation.servings,
    )
    requirement = case((Donation.servings <= capacity, 5), else_=0)
    return distance_score + category_score + urgency + quantity + requirement


def match_donation(donation, ngo_profile):
    distance = distance_km(donation.latitude, donation.longitude, ngo_profile.latitude, ngo_profile.longitude)
    hours = max(0, (as_utc(donation.expires_at) - utcnow()).total_seconds()/3600)
    distance_score = max(0, 30 - (distance or 0) * 1.5) if distance is not None else 0
    category_score = 25 if donation.category in ngo_profile.required_categories else (10 if not ngo_profile.required_categories else 0)
    urgency = 20 if hours <= 2 else (15 if hours <= 6 else 8)
    capacity = ngo_profile.daily_capacity
    quantity = 20 * min(capacity, donation.servings) / max(capacity, donation.servings)
    requirement = 5 if donation.servings <= capacity else 0
    return {'distance_km': distance, 'match_score': round(distance_score + category_score + urgency + quantity + requirement), 'match_breakdown': {'distance': round(distance_score), 'category': category_score, 'urgency': urgency, 'quantity': round(quantity), 'capacity': requirement}}
