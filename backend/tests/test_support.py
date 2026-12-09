"""Boundary tests for reporting, private files and administrator actions."""

import io
from datetime import timedelta
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.database import Base, get_db
from app.dependencies import get_current_user
from app.models import Complaint, Donation, DonationRequest, DonorProfile, FoodCategory, NGOProfile, Notification, Pickup, Role, Upload, User, VolunteerProfile
from app.routers import admin, support, uploads
from app.services.storage import S3Storage, VercelBlobStorage
from app.services.workflow import utcnow


@pytest.fixture
def community(tmp_path, monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    db = Session()
    db.add_all([Role(name=role) for role in ["DONOR", "NGO", "VOLUNTEER", "ADMIN"]])
    db.add(FoodCategory(name="Cooked meals"))
    db.commit()
    users = {}
    for key, role in [("donor", "DONOR"), ("other", "DONOR"), ("ngo", "NGO"), ("volunteer", "VOLUNTEER"), ("admin", "ADMIN")]:
        account = User(name=key.title(), email=f"{key}@example.org", password_hash="unused-fixture", role=role, phone="1234567890")
        if role == "DONOR":
            account.donor_profile = DonorProfile(city="Pune")
        elif role == "NGO":
            account.ngo_profile = NGOProfile(organization_name="Community kitchen", registration_number="NGO-123", contact_person="Maya", city="Pune", daily_capacity=500, required_categories=["Cooked meals"])
        elif role == "VOLUNTEER":
            account.volunteer_profile = VolunteerProfile(city="Pune")
        db.add(account)
        users[key] = account
    db.commit()
    settings = get_settings()
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "storage_backend", "local")
    monkeypatch.setattr(settings, "app_env", "test")
    app = FastAPI()
    for router in (support.router, admin.router, uploads.router):
        app.include_router(router, prefix="/api")
    app.dependency_overrides[get_db] = lambda: db
    state = {"user": users["donor"]}
    app.dependency_overrides[get_current_user] = lambda: state["user"]
    with TestClient(app) as client:
        yield client, db, users, state
    db.close()
    engine.dispose()


def make_donation(db, users, status="AVAILABLE", servings=20, quantity=10):
    now = utcnow()
    donation = Donation(donor_id=users["donor"].id, ngo_id=users["ngo"].id if status != "AVAILABLE" else None, volunteer_id=users["volunteer"].id if status == "COMPLETED" else None, title="Fresh community lunch", category="Cooked meals", food_type="Prepared", quantity_kg=quantity, servings=servings, prepared_at=now - timedelta(hours=1), expires_at=now + timedelta(hours=4), dietary_type="VEGETARIAN", pickup_address="Private kitchen address", city="Pune", latitude=18.52, longitude=73.85, pickup_start=now, pickup_end=now + timedelta(hours=2), safety_confirmed=True, status=status)
    db.add(donation)
    db.commit()
    return donation


def image_bytes():
    stream = io.BytesIO()
    Image.new("RGB", (10, 10), "green").save(stream, format="PNG")
    return stream.getvalue()


def test_notifications_are_private_and_read_actions_are_scoped(community):
    client, db, users, state = community
    mine = Notification(user_id=users["donor"].id, title="Mine", message="Private")
    other = Notification(user_id=users["other"].id, title="Other", message="Private")
    db.add_all([mine, other])
    db.commit()
    result = client.get("/api/notifications").json()
    assert result["total"] == result["unread_count"] == 1
    assert result["items"][0]["id"] == mine.id
    assert client.patch(f"/api/notifications/{other.id}/read").status_code == 404
    assert client.post("/api/notifications/read-all").status_code == 200
    assert client.get("/api/notifications").json()["unread_count"] == 0
    db.refresh(other)
    assert not other.is_read


def test_verification_requires_private_owned_document_and_admin(community):
    client, db, users, state = community
    endpoint = f"/api/admin/ngos/{users['ngo'].id}/verify"
    assert client.post(endpoint, json={"status": "VERIFIED"}).status_code == 403
    state["user"] = users["admin"]
    assert client.post(endpoint, json={"status": "VERIFIED"}).status_code == 409
    state["user"] = users["ngo"]
    result = client.post("/api/uploads", data={"purpose": "VERIFICATION"}, files={"file": ("verification.png", image_bytes(), "image/png")})
    assert result.status_code == 201, result.text
    upload_id = result.json()["id"]
    users["ngo"].ngo_profile.verification_document_id = upload_id
    db.commit()
    assert client.get(f"/api/uploads/{upload_id}").status_code == 200
    state["user"] = users["other"]
    assert client.get(f"/api/uploads/{upload_id}").status_code == 404
    state["user"] = users["admin"]
    assert client.get(f"/api/uploads/{upload_id}").status_code == 200
    result = client.post(endpoint, json={"status": "VERIFIED"})
    assert result.status_code == 200, result.text
    assert result.json()["profile"]["verification_status"] == "VERIFIED"
    assert client.post(endpoint, json={"status": "REJECTED"}).status_code == 422


def test_uploads_validate_signatures_purpose_and_size(community, monkeypatch):
    client, db, users, state = community
    assert client.post("/api/uploads", data={"purpose": "VERIFICATION"}, files={"file": ("fake.pdf", b"bad", "application/pdf")}).status_code == 403
    assert client.post("/api/uploads", data={"purpose": "FOOD_IMAGE"}, files={"file": ("fake.png", b"not-an-image", "image/png")}).status_code == 400
    assert client.post("/api/uploads", data={"purpose": "FOOD_IMAGE"}, files={"file": ("vector.svg", b"<svg></svg>", "image/svg+xml")}).status_code == 400
    result = client.post("/api/uploads", data={"purpose": "FOOD_IMAGE"}, files={"file": ("food.png", image_bytes() + b"TRAILING-SECRET", "image/png")})
    assert result.status_code == 201
    downloaded = client.get(result.json()["url"])
    assert downloaded.status_code == 200
    assert b"TRAILING-SECRET" not in downloaded.content
    state["user"] = users["other"]
    assert client.get(result.json()["url"]).status_code == 404
    monkeypatch.setattr(get_settings(), "max_upload_bytes", 10)
    assert client.post("/api/uploads", data={"purpose": "COMPLAINT"}, files={"file": ("food.png", image_bytes(), "image/png")}).status_code == 413


def test_upload_access_is_private_and_checks_local_file_exists(community, monkeypatch):
    client, db, users, state = community
    state["user"] = users["ngo"]
    result = client.post("/api/uploads", data={"purpose": "VERIFICATION"}, files={"file": ("registration.png", image_bytes(), "image/png")})
    assert result.status_code == 201, result.text
    uploaded = result.json()
    endpoint = f"{uploaded['url']}/access"
    for role in ("ngo", "admin"):
        state["user"] = users[role]
        response = client.get(endpoint)
        assert response.status_code == 200, response.text
        assert response.json() == {"download_url": None, "filename": "registration.png"}
        assert response.headers["Cache-Control"] == "private, no-store"
    state["user"] = users["other"]
    assert client.get(endpoint).status_code == 404
    assert client.get("/api/uploads/missing/access").status_code == 404
    with monkeypatch.context() as context:
        context.delitem(client.app.dependency_overrides, get_current_user)
        response = client.get(endpoint)
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"
    state["user"] = users["ngo"]
    record = db.get(Upload, uploaded["id"])
    uploads.get_storage().path(record.storage_key).unlink()
    assert client.get(endpoint).status_code == 404
    assert client.get(uploaded["url"]).status_code == 404


@pytest.mark.parametrize("purpose,owner,disposition", [("VERIFICATION", "ngo", "attachment"), ("FOOD_IMAGE", "donor", "inline")])
def test_s3_access_signs_only_after_authorization_and_preserves_download_response(community, monkeypatch, purpose, owner, disposition):
    client, db, users, state = community
    state["user"] = users[owner]
    result = client.post("/api/uploads", data={"purpose": purpose}, files={"file": ("private.png", image_bytes(), "image/png")})
    assert result.status_code == 201, result.text
    uploaded = result.json()
    record = db.get(Upload, uploaded["id"])
    endpoint = f"{uploaded['url']}/access"
    storage = object.__new__(S3Storage)
    storage.bucket = "private-test-bucket"
    storage.client = Mock()
    signed_url = "https://storage.example.org/private.png?signature=test-only"
    storage.client.generate_presigned_url.return_value = signed_url
    factory = Mock(return_value=storage)
    monkeypatch.setattr(uploads, "get_storage", factory)

    state["user"] = users["other"]
    assert client.get(endpoint).status_code == 404
    assert client.get(uploaded["url"], follow_redirects=False).status_code == 404
    with monkeypatch.context() as context:
        context.delitem(client.app.dependency_overrides, get_current_user)
        assert client.get(endpoint).status_code == 401
    factory.assert_not_called()
    storage.client.generate_presigned_url.assert_not_called()

    for role in (owner, "admin"):
        state["user"] = users[role]
        response = client.get(endpoint)
        assert response.status_code == 200, response.text
        assert response.json() == {"download_url": signed_url, "filename": "private.png"}
        assert response.headers["Cache-Control"] == "private, no-store"
        storage.client.generate_presigned_url.assert_called_with(
            "get_object",
            Params={
                "Bucket": storage.bucket,
                "Key": record.storage_key,
                "ResponseContentType": "image/png",
                "ResponseContentDisposition": f'{disposition}; filename="private.png"',
                "ResponseCacheControl": "private, no-store",
            },
            ExpiresIn=60,
        )
    original = client.get(uploaded["url"], follow_redirects=False)
    assert original.status_code == 307
    assert original.headers["Location"] == signed_url
    assert original.headers["Cache-Control"] == "private, no-store"

    storage.client.generate_presigned_url.side_effect = RuntimeError("Internal credential details must stay private")
    response = client.get(endpoint)
    assert response.status_code == 503
    assert response.json() == {"detail": "File storage is temporarily unavailable"}


def test_vercel_blob_access_stays_through_authenticated_api(community, monkeypatch):
    client, db, users, state = community
    state["user"] = users["ngo"]
    result = client.post("/api/uploads", data={"purpose": "VERIFICATION"}, files={"file": ("private.png", image_bytes(), "image/png")})
    assert result.status_code == 201, result.text
    uploaded = result.json()

    storage = object.__new__(VercelBlobStorage)
    storage.exists = Mock(return_value=True)
    storage.read = Mock(return_value=b"private blob bytes")
    factory = Mock(return_value=storage)
    monkeypatch.setattr(uploads, "get_storage", factory)

    state["user"] = users["ngo"]
    descriptor = client.get(f"{uploaded['url']}/access")
    assert descriptor.status_code == 200
    assert descriptor.json() == {"download_url": None, "filename": "private.png"}
    downloaded = client.get(uploaded["url"])
    assert downloaded.status_code == 200
    assert downloaded.content == b"private blob bytes"
    assert downloaded.headers["Content-Disposition"] == 'attachment; filename="private.png"'
    storage.exists.assert_called()
    storage.read.assert_called_once()

    state["user"] = users["other"]
    assert client.get(f"{uploaded['url']}/access").status_code == 404
    assert client.get(uploaded["url"]).status_code == 404
    assert storage.read.call_count == 1


def test_reviews_require_completed_participation_and_are_unique(community):
    client, db, users, state = community
    donation = make_donation(db, users)
    body = {"donation_id": donation.id, "rating": 5}
    assert client.post("/api/reviews", json=body).status_code == 409
    donation.status = "COMPLETED"
    donation.ngo_id = users["ngo"].id
    donation.volunteer_id = users["volunteer"].id
    db.commit()
    state["user"] = users["other"]
    assert client.post("/api/reviews", json=body).status_code == 403
    state["user"] = users["donor"]
    result = client.post("/api/reviews", json=body)
    assert result.status_code == 201, result.text
    assert result.json()["target_id"] == users["ngo"].id
    assert client.post("/api/reviews", json=body).status_code == 409
    assert client.get("/api/reviews").json()["average_rating"] == 5
    state["user"] = users["ngo"]
    assert client.post("/api/reviews", json={**body, "rating": 4}).json()["target_id"] == users["volunteer"].id
    summary = client.get(f"/api/reviews/summary/{users['volunteer'].id}").json()
    assert summary["average_rating"] == 4 and summary["total"] == 1
    state["user"] = users["other"]
    assert client.get("/api/reviews", params={"donation_id": donation.id}).status_code == 403


def test_complaint_ownership_and_audited_admin_resolution(community):
    client, db, users, state = community
    donation = make_donation(db, users)
    payload = {"category": "FOOD_QUALITY", "description": "Food packaging was damaged at pickup.", "donation_id": donation.id}
    state["user"] = users["other"]
    assert client.post("/api/complaints", json=payload).status_code == 403
    state["user"] = users["donor"]
    result = client.post("/api/complaints", json=payload)
    assert result.status_code == 201, result.text
    complaint_id = result.json()["id"]
    assert client.get("/api/complaints").json()["total"] == 1
    assert client.get("/api/admin/complaints").status_code == 403
    state["user"] = users["other"]
    assert client.get("/api/complaints").json()["total"] == 0
    state["user"] = users["admin"]
    assert client.patch(f"/api/admin/complaints/{complaint_id}", json={"status": "UNDER_REVIEW", "admin_response": "We are reviewing the pickup."}).status_code == 200
    assert client.patch(f"/api/admin/complaints/{complaint_id}", json={"status": "RESOLVED", "admin_response": "Packaging guidance has been provided."}).status_code == 200
    assert client.patch(f"/api/admin/complaints/{complaint_id}", json={"status": "OPEN", "admin_response": "Reopening without a valid transition."}).status_code == 409
    assert client.get("/api/admin/audit-logs").json()["total"] == 3


def test_impact_is_completed_only_and_dashboard_is_role_scoped(community):
    client, db, users, state = community
    complete = make_donation(db, users, "COMPLETED", servings=40, quantity=20)
    make_donation(db, users, servings=100, quantity=50)
    db.add(Pickup(donation_id=complete.id, volunteer_id=users["volunteer"].id, status="COMPLETED", distance_km=7.5))
    db.commit()
    impact = client.get("/api/impact").json()
    assert impact == {"total_donations": 2, "meals_donated": 40, "food_distributed_kg": 20, "completed_pickups": 1, "ngos_helped": 1, "volunteers": 1, "food_waste_prevented_kg": 20}
    result = client.get("/api/dashboard")
    assert result.status_code == 200, result.text
    assert result.json()["stats"]["total_donations"] == 2
    assert "total_users" not in result.json()["stats"]
    state["user"] = users["other"]
    result = client.get("/api/dashboard").json()
    assert result["stats"]["total_donations"] == 0
    assert result["recent_donations"] == []
    state["user"] = users["admin"]
    result = client.get("/api/dashboard").json()
    assert result["stats"]["total_users"] == 5
    assert result["stats"]["pending_verifications"] == 1
    assert sum(point["value"] for point in result["monthly"]) == 2


def test_admin_permissions_categories_and_suspension(community):
    client, db, users, state = community
    assert client.get("/api/admin/users").status_code == 403
    state["user"] = users["admin"]
    assert client.patch(f"/api/admin/users/{users['admin'].id}", json={"is_active": False}).status_code == 409
    assert client.patch(f"/api/admin/users/{users['other'].id}", json={"is_active": False}).json()["is_active"] is False
    result = client.post("/api/admin/categories", json={"name": "Fresh fruit"})
    assert result.status_code == 201
    category_id = result.json()["id"]
    assert client.post("/api/admin/categories", json={"name": "FRESH FRUIT"}).status_code == 409
    assert client.patch(f"/api/admin/categories/{category_id}", json={"is_active": False}).status_code == 200
    assert "Fresh fruit" not in {item["name"] for item in client.get("/api/categories").json()}
    assert "Fresh fruit" in {item["name"] for item in client.get("/api/admin/categories").json()}


def test_ngo_dashboard_excludes_food_received_by_another_ngo(community):
    client, db, users, state = community
    other_ngo = User(name="Another NGO", email="different@example.org", password_hash="unused", role="NGO")
    other_ngo.ngo_profile = NGOProfile(organization_name="Other kitchen", registration_number="OTHER-123", contact_person="Arun", city="Pune", daily_capacity=50, verification_status="VERIFIED")
    db.add(other_ngo)
    db.commit()
    completed_elsewhere = make_donation(db, users, "COMPLETED", servings=99)
    completed_elsewhere.ngo_id = other_ngo.id
    db.add(DonationRequest(donation_id=completed_elsewhere.id, ngo_id=users["ngo"].id, status="REJECTED"))
    mine = make_donation(db, users, "COMPLETED", servings=12, quantity=6)
    offer = make_donation(db, users, "ACCEPTED")
    offer.ngo_confirmed = False
    db.commit()
    state["user"] = users["ngo"]
    result = client.get("/api/dashboard")
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["stats"]["meals_received"] == 12
    assert data["stats"]["food_distributed_kg"] == 6
    assert data["stats"]["completed_donations"] == 1
    assert data["stats"]["available_pickups"] == 0
    assert sum(month["completed"] for month in data["monthly"]) == 1


def test_admin_assignment_requires_verified_ngo_and_confirmation(community):
    client, db, users, state = community
    donation = make_donation(db, users)
    endpoint = f"/api/admin/donations/{donation.id}/assign-ngo"
    state["user"] = users["admin"]
    assert client.post(endpoint, json={"ngo_id": users["ngo"].id}).status_code == 409
    users["ngo"].ngo_profile.verification_status = "VERIFIED"
    db.commit()
    result = client.post(endpoint, json={"ngo_id": users["ngo"].id})
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "ACCEPTED"
    assert result.json()["ngo_confirmed"] is False
    assert result.json()["pickup"]["status"] == "AVAILABLE"
    assert client.post(endpoint, json={"ngo_id": users["ngo"].id}).status_code == 409


def test_admin_assignment_preserves_selected_request_and_notifies_declined_ngo(community):
    client, db, users, state = community
    selected = users['ngo']
    selected.ngo_profile.verification_status = 'VERIFIED'
    other = User(name='Other NGO', email='offer-other@example.org', password_hash='unused', role='NGO')
    other.ngo_profile = NGOProfile(organization_name='Other community', registration_number='OFFER-OTHER', contact_person='Sam', city='Pune', daily_capacity=100, verification_status='VERIFIED')
    db.add(other)
    db.commit()
    donation = make_donation(db, users)
    donation.status = 'REQUESTED'
    requested = DonationRequest(donation_id=donation.id, ngo_id=selected.id, status='PENDING')
    declined = DonationRequest(donation_id=donation.id, ngo_id=other.id, status='PENDING')
    db.add_all([requested, declined])
    db.commit()
    state['user'] = users['admin']
    response = client.post(f'/api/admin/donations/{donation.id}/assign-ngo', json={'ngo_id': selected.id})
    assert response.status_code == 200, response.text
    db.refresh(requested)
    db.refresh(declined)
    assert requested.status == 'ACCEPTED'
    assert declined.status == 'REJECTED'
    assert response.json()['ngo_confirmed'] is False
    assert db.scalar(select(Notification).where(Notification.user_id == other.id, Notification.title == 'Donation matched elsewhere'))


@pytest.mark.parametrize("endpoint_suffix", ["", "/access"])
def test_food_image_access_follows_participation_and_available_tasks(community, endpoint_suffix):
    client, db, users, state = community
    uploaded = client.post("/api/uploads", data={"purpose": "FOOD_IMAGE"}, files={"file": ("meal.png", image_bytes(), "image/png")}).json()
    endpoint = uploaded["url"] + endpoint_suffix
    donation = make_donation(db, users, "ACCEPTED")
    donation.image_id = uploaded["id"]
    donation.ngo_confirmed = False
    db.commit()
    state["user"] = users["other"]
    assert client.get(endpoint).status_code == 404
    state["user"] = users["volunteer"]
    assert client.get(endpoint).status_code == 404
    donation.ngo_confirmed = True
    db.commit()
    assert client.get(endpoint).status_code == 200
    donation.expires_at = utcnow() - timedelta(minutes=1)
    db.commit()
    assert client.get(endpoint).status_code == 404
    state["user"] = users["ngo"]
    assert client.get(endpoint).status_code == 200


@pytest.mark.parametrize("endpoint_suffix", ["", "/access"])
def test_shared_food_image_can_be_viewed_through_any_visible_donation(community, endpoint_suffix):
    client, db, users, state = community
    uploaded = client.post("/api/uploads", data={"purpose": "FOOD_IMAGE"}, files={"file": ("meal.png", image_bytes(), "image/png")}).json()
    endpoint = uploaded["url"] + endpoint_suffix
    recipient = User(name="Different kitchen", email="recipient@example.org", password_hash="unused", role="NGO")
    recipient.ngo_profile = NGOProfile(organization_name="Different kitchen", registration_number="DIFFERENT-001", contact_person="Arun", city="Pune", daily_capacity=100)
    db.add(recipient)
    db.commit()
    earlier = make_donation(db, users, "COMPLETED")
    earlier.ngo_id = recipient.id
    earlier.image_id = uploaded["id"]
    available = make_donation(db, users)
    available.image_id = uploaded["id"]
    db.commit()
    state["user"] = users["other"]
    assert client.get(endpoint).status_code == 200
    available.status = "COMPLETED"
    db.add(DonationRequest(donation_id=available.id, ngo_id=users["ngo"].id, status="REJECTED"))
    db.commit()
    assert client.get(endpoint).status_code == 404
    state["user"] = users["ngo"]
    assert client.get(endpoint).status_code == 200
