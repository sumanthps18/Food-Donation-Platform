"""Exercise authenticated food rescue operations using isolated database sessions."""

from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
import os
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateSchema, DropSchema

from app.database import Base, get_db
from app.models import Donation, DonationRequest, DonorProfile, FoodCategory, NGOProfile, Role, User, VolunteerProfile
from app.routers import auth, donations, ngos, pickups, users
from app.security import _attempts, create_access_token, hash_password
from app.services.workflow import utcnow


@pytest.fixture
def rescue_api():
    test_url = os.environ.get('TEST_DATABASE_URL')
    schema = None
    if test_url:
        url = make_url(test_url)
        dedicated_database = url.database == 'secondserve_test' or (url.database or '').startswith('secondserve_test_')
        if url.get_backend_name() != 'postgresql' or not dedicated_database:
            pytest.fail('TEST_DATABASE_URL must use a dedicated PostgreSQL database named secondserve_test or secondserve_test_<suffix>')
        schema = f'core_test_{uuid4().hex}'
        engine = create_engine(url)
        with engine.begin() as connection:
            connection.execute(CreateSchema(schema))
        engine = engine.execution_options(schema_translate_map={None: schema})
    else:
        engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)

        @event.listens_for(engine, 'connect')
        def enable_foreign_keys(connection, _):
            connection.execute('PRAGMA foreign_keys=ON')

    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    password_hash = hash_password('fixture-password')
    account_ids = {}
    with sessions() as db:
        db.add_all(Role(name=role) for role in ('DONOR', 'NGO', 'VOLUNTEER', 'ADMIN'))
        db.add(FoodCategory(name='Cooked meals'))
        db.commit()
        for name, role in [('donor', 'DONOR'), ('outsider', 'DONOR'), ('ngo', 'NGO'), ('other_ngo', 'NGO'), ('pending_ngo', 'NGO'), ('volunteer', 'VOLUNTEER'), ('other_volunteer', 'VOLUNTEER'), ('admin', 'ADMIN')]:
            account = User(name=name, email=f'{name}@example.org', phone='1234567890', role=role, password_hash=password_hash)
            location = dict(address=f'Private {name} address', city='Pune', latitude=18.52, longitude=73.85)
            if role == 'DONOR':
                account.donor_profile = DonorProfile(**location)
            elif role == 'NGO':
                account.ngo_profile = NGOProfile(**location, organization_name=f'{name} kitchen', registration_number=name, contact_person='Maya', district='Pune', state='Maharashtra', pincode='411001', daily_capacity=100, verification_status='PENDING' if name == 'pending_ngo' else 'VERIFIED')
            elif role == 'VOLUNTEER':
                account.volunteer_profile = VolunteerProfile(**location, district='Pune', vehicle_type='Bicycle', availability='Weekdays', service_area='Pune')
            db.add(account)
            db.flush()
            account_ids[name] = account.id
        db.commit()

    def database_session():
        with sessions() as db:
            try:
                yield db
            except Exception:
                db.rollback()
                raise

    application = FastAPI()
    for router in (auth.router, users.router, donations.router, ngos.router, pickups.router, pickups.volunteers_router):
        application.include_router(router, prefix='/api')
    application.dependency_overrides[get_db] = database_session
    tokens = {name: {'Authorization': f'Bearer {create_access_token(account_id)}'} for name, account_id in account_ids.items()}
    _attempts.clear()
    try:
        with TestClient(application) as client:
            yield client, sessions, account_ids, tokens
    finally:
        if schema:
            with engine.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
        engine.dispose()
        _attempts.clear()


def donation_payload(**changes):
    now = utcnow()
    return {
        'title': 'Fresh community lunch', 'category': 'Cooked meals', 'quantity_kg': 10,
        'servings': 40, 'prepared_at': (now - timedelta(hours=1)).isoformat(),
        'expires_at': (now + timedelta(hours=4)).isoformat(), 'dietary_type': 'VEGETARIAN',
        'pickup_address': 'Private kitchen address', 'city': 'Pune', 'latitude': 18.52, 'longitude': 73.85,
        'pickup_start': (now - timedelta(minutes=10)).isoformat(),
        'pickup_end': (now + timedelta(hours=2)).isoformat(), 'safety_confirmed': True,
        'special_instructions': 'Private entry code 123', **changes,
    }


def publish(client, tokens, **changes):
    response = client.post('/api/donations', headers=tokens['donor'], json=donation_payload(**changes))
    assert response.status_code == 201, response.text
    return response.json()['id']


def match(client, tokens, donation_id):
    response = client.post(f'/api/donations/{donation_id}/requests', headers=tokens['ngo'], json={})
    assert response.status_code == 201, response.text
    response = client.post(f'/api/donations/{donation_id}/accept', headers=tokens['donor'], json={'request_id': response.json()['id']})
    assert response.status_code == 200, response.text
    return response.json()


def test_registration_login_logout_and_role_boundaries(rescue_api):
    client, sessions, account_ids, tokens = rescue_api
    body = {'name': 'New Donor', 'email': 'new@example.org', 'phone': '1234567890', 'password': '  meaningful spaces  ', 'role': 'DONOR', 'profile': {'city': 'Pune'}}
    assert client.get('/api/auth/me').status_code == 401
    assert client.post('/api/auth/register', json={**body, 'role': 'ADMIN'}).status_code == 422
    created = client.post('/api/auth/register', json=body)
    assert created.status_code == 201, created.text
    assert 'password_hash' not in created.json()
    assert client.post('/api/auth/register', json={**body, 'email': 'NEW@example.org'}).status_code == 409
    assert client.post('/api/auth/login', json={'email': body['email'], 'password': body['password'].strip()}).status_code == 401
    login = client.post('/api/auth/login', json={'email': body['email'], 'password': body['password']})
    assert login.status_code == 200, login.text
    headers = {'Authorization': f"Bearer {login.json()['access_token']}"}
    assert client.get('/api/auth/me', headers=headers).json()['id'] == created.json()['id']
    assert client.patch('/api/users/me', headers=headers, json={'role': 'ADMIN'}).status_code == 422
    assert client.post('/api/auth/logout', headers=headers).status_code == 200
    assert client.get('/api/auth/me', headers=headers).status_code == 401
    assert client.get('/api/volunteers', headers=tokens['donor']).status_code == 403
    with sessions() as db:
        db.get(User, account_ids['donor']).is_active = False
        db.commit()
    assert client.get('/api/auth/me', headers=tokens['donor']).status_code == 401
    assert client.post('/api/auth/login', json={'email': 'donor@example.org', 'password': 'fixture-password'}).status_code == 401


def test_complete_rescue_with_privacy_ownership_and_transition_checks(rescue_api):
    client, sessions, account_ids, tokens = rescue_api
    donation_id = publish(client, tokens)
    endpoint = f'/api/donations/{donation_id}'
    discovered = client.get(endpoint, headers=tokens['ngo']).json()
    assert not {'pickup_address', 'latitude', 'longitude', 'special_instructions'} & discovered.keys()
    assert 'phone' not in discovered['donor']
    assert client.patch(endpoint, headers=tokens['outsider'], json={'title': 'Attempted edit'}).status_code == 403
    assert client.post(endpoint + '/requests', headers=tokens['pending_ngo'], json={}).status_code == 403
    second_request = client.post(endpoint + '/requests', headers=tokens['other_ngo'], json={})
    assert second_request.status_code == 201
    assigned = match(client, tokens, donation_id)
    assert assigned['status'] == 'ACCEPTED'
    assert assigned['pickup']['status'] == 'AVAILABLE'
    assert {item['status'] for item in assigned['requests']} == {'ACCEPTED', 'REJECTED'}
    rejected_view = client.get(endpoint, headers=tokens['other_ngo']).json()
    assert len(rejected_view['requests']) == 1
    assert rejected_view['requests'][0]['status'] == 'REJECTED'
    assert 'pickup_address' not in rejected_view
    assert client.get(endpoint, headers=tokens['outsider']).status_code == 403
    assert client.patch(endpoint, headers=tokens['donor'], json={'servings': 50}).status_code == 409
    task = f'/api/pickups/{donation_id}'
    claimed = client.post(task + '/claim', headers=tokens['volunteer'])
    assert claimed.status_code == 200, claimed.text
    assert claimed.json()['pickup_address'] == 'Private kitchen address'
    assert claimed.json()['ngo']['profile']['address'] == 'Private ngo address'
    assert client.post(task + '/claim', headers=tokens['other_volunteer']).status_code == 409
    assert client.post(task + '/transition', headers=tokens['other_volunteer'], json={'status': 'PICKED_UP'}).status_code == 403
    assert client.post(task + '/transition', headers=tokens['volunteer'], json={'status': 'DELIVERED'}).status_code == 409
    for status in ('PICKED_UP', 'IN_TRANSIT', 'DELIVERED'):
        result = client.post(task + '/transition', headers=tokens['volunteer'], json={'status': status})
        assert result.status_code == 200, result.text
        assert result.json()['status'] == status
        if status == 'PICKED_UP':
            assert client.post(endpoint + '/cancel', headers=tokens['donor'], json={'reason': 'Cannot collect today'}).status_code == 409
    assert client.post(endpoint + '/complete', headers=tokens['other_ngo']).status_code == 403
    completed = client.post(endpoint + '/complete', headers=tokens['ngo'])
    assert completed.status_code == 200, completed.text
    assert completed.json()['status'] == completed.json()['pickup']['status'] == 'COMPLETED'
    assert completed.json()['pickup']['completed_at']
    assert client.post(endpoint + '/complete', headers=tokens['ngo']).status_code == 409


def test_future_pickup_window_and_volunteer_release(rescue_api):
    client, sessions, account_ids, tokens = rescue_api
    donation_id = publish(client, tokens, pickup_start=(utcnow() + timedelta(hours=1)).isoformat())
    match(client, tokens, donation_id)
    endpoint = f'/api/pickups/{donation_id}'
    assigned = client.post(endpoint + '/assign', headers=tokens['admin'], json={'volunteer_id': account_ids['volunteer']})
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()['status'] == 'VOLUNTEER_ASSIGNED'
    assert client.post(endpoint + '/transition', headers=tokens['volunteer'], json={'status': 'VOLUNTEER_ACCEPTED'}).status_code == 200
    before_window = client.post(endpoint + '/transition', headers=tokens['volunteer'], json={'status': 'PICKED_UP'})
    assert before_window.status_code == 409
    assert 'not started' in before_window.json()['detail']
    released = client.post(endpoint + '/cancel', headers=tokens['volunteer'], json={'reason': 'Bicycle needs repair'})
    assert released.status_code == 200, released.text
    assert released.json()['status'] == 'ACCEPTED'
    assert released.json()['volunteer_id'] is None
    assert client.get('/api/pickups', headers=tokens['other_volunteer']).json()['total'] == 1
    assert client.post(endpoint + '/claim', headers=tokens['other_volunteer']).status_code == 200


def test_request_time_expiry_closes_pending_requests(rescue_api):
    client, sessions, account_ids, tokens = rescue_api
    donation_id = publish(client, tokens)
    endpoint = f'/api/donations/{donation_id}'
    requested = client.post(endpoint + '/requests', headers=tokens['ngo'], json={})
    assert requested.status_code == 201
    with sessions() as db:
        db.get(Donation, donation_id).expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
    response = client.post(endpoint + '/accept', headers=tokens['donor'], json={'request_id': requested.json()['id']})
    assert response.status_code == 409
    with sessions() as db:
        assert db.get(Donation, donation_id).status == 'EXPIRED'
        assert db.scalar(select(DonationRequest).where(DonationRequest.donation_id == donation_id)).status == 'REJECTED'


def test_distance_filter_preserves_requested_order(rescue_api):
    client, sessions, account_ids, tokens = rescue_api
    small = publish(client, tokens, servings=10)
    large = publish(client, tokens, servings=80, latitude=18.60)
    results = client.get('/api/donations', headers=tokens['ngo'], params={'sort': 'quantity', 'max_distance_km': 30}).json()
    assert [item['id'] for item in results['items']] == [large, small]
    nearest = client.get('/api/donations', headers=tokens['ngo'], params={'sort': 'nearest', 'max_distance_km': 30}).json()
    assert [item['id'] for item in nearest['items']] == [small, large]
    page = client.get('/api/donations', headers=tokens['ngo'], params={'sort': 'quantity', 'max_distance_km': 30, 'page': 2, 'page_size': 1}).json()
    assert page['total'] == 2 and page['items'][0]['id'] == small


def test_ngo_identity_update_requires_reverification(rescue_api):
    client, sessions, account_ids, tokens = rescue_api
    assert client.patch('/api/users/me', headers=tokens['ngo'], json={'profile': {'verification_status': 'VERIFIED'}}).status_code == 422
    updated = client.patch('/api/users/me', headers=tokens['ngo'], json={'profile': {'organization_name': 'A renamed community kitchen'}})
    assert updated.status_code == 200, updated.text
    assert updated.json()['profile']['verification_status'] == 'PENDING'
    assert client.get('/api/ngos/recommendations', headers=tokens['ngo']).status_code == 403


def test_postgres_serializes_competing_volunteer_claims(rescue_api):
    client, sessions, account_ids, tokens = rescue_api
    if sessions.kw['bind'].dialect.name != 'postgresql':
        pytest.skip('Row-lock concurrency requires the opt-in PostgreSQL test database')
    donation_id = publish(client, tokens)
    match(client, tokens, donation_id)
    ready = Barrier(2)

    def claim(account):
        ready.wait(timeout=10)
        return client.post(f'/api/pickups/{donation_id}/claim', headers=tokens[account])

    with ThreadPoolExecutor(max_workers=2) as workers:
        responses = list(workers.map(claim, ('volunteer', 'other_volunteer')))
    assert sorted(response.status_code for response in responses) == [200, 409]
    winner = next(response.json()['volunteer_id'] for response in responses if response.status_code == 200)
    with sessions() as db:
        donation = db.get(Donation, donation_id)
        assert donation.volunteer_id == donation.pickup.volunteer_id == winner
        assert donation.status == 'VOLUNTEER_ACCEPTED'


@pytest.mark.parametrize('changes', [
    {'safety_confirmed': False}, {'latitude': 91}, {'quantity_kg': 0},
    {'prepared_at': '2025-01-01T12:00:00'}, {'expires_at': '2025-01-01T12:00:00Z'},
    {'category': 'Inactive category'},
])
def test_invalid_donations_are_rejected(rescue_api, changes):
    client, sessions, account_ids, tokens = rescue_api
    assert client.post('/api/donations', headers=tokens['donor'], json=donation_payload(**changes)).status_code == 422


def test_recommendations_rank_in_database_before_paginating(rescue_api):
    client, sessions, account_ids, tokens = rescue_api
    with sessions() as db:
        db.get(User, account_ids['ngo']).ngo_profile.required_categories = ['Cooked meals']
        db.commit()
    far = publish(client, tokens, title='Far community lunch', servings=10, latitude=19.52)
    best = publish(client, tokens, title='Best community lunch', servings=100)
    middle = publish(client, tokens, title='Nearby community lunch', servings=20)
    response = client.get('/api/ngos/recommendations', headers=tokens['ngo'], params={'page_size': 2})
    assert response.status_code == 200, response.text
    page = response.json()
    assert page['total'] == 3
    assert [item['id'] for item in page['items']] == [best, middle]
    assert page['items'][0]['match_score'] > page['items'][1]['match_score']
    assert 'latitude' not in page['items'][0]
    last_page = client.get('/api/ngos/recommendations', headers=tokens['ngo'], params={'page_size': 2, 'page': 2}).json()
    assert [item['id'] for item in last_page['items']] == [far]
    filtered = client.get('/api/donations', headers=tokens['ngo'], params={'sort': 'recommended', 'q': 'Nearby'}).json()
    assert filtered['total'] == 1 and filtered['items'][0]['id'] == middle


def test_participant_responses_exclude_unnecessary_private_profile_fields(rescue_api):
    client, sessions, account_ids, tokens = rescue_api
    donation_id = publish(client, tokens)
    match(client, tokens, donation_id)
    claimed = client.post(f'/api/pickups/{donation_id}/claim', headers=tokens['volunteer']).json()
    assert claimed['ngo']['profile']['address'] == 'Private ngo address'
    for person in ['donor', 'ngo', 'volunteer']:
        assert not {'email', 'is_active', 'password_hash'} & claimed[person].keys()
        assert not {'registration_number', 'verification_document_id', 'verification_reason', 'contact_person'} & claimed[person]['profile'].keys()
    for person in ['donor', 'volunteer']:
        assert not {'address', 'latitude', 'longitude'} & claimed[person]['profile'].keys()
    assert claimed['requests'] == []


def test_ngo_pin_change_requires_reverification_and_blocks_new_pickups(rescue_api):
    client, sessions, account_ids, tokens = rescue_api
    donation_id = publish(client, tokens)
    match(client, tokens, donation_id)
    assert client.get('/api/pickups', headers=tokens['volunteer']).json()['total'] == 1
    updated = client.patch('/api/users/me', headers=tokens['ngo'], json={'profile': {'latitude': 19.0, 'longitude': 74.0}})
    assert updated.status_code == 200, updated.text
    assert updated.json()['profile']['verification_status'] == 'PENDING'
    assert client.get('/api/pickups', headers=tokens['volunteer']).json()['total'] == 0
    assert client.post(f'/api/pickups/{donation_id}/claim', headers=tokens['volunteer']).status_code == 403


def test_suspended_destination_is_hidden_from_available_pickups(rescue_api):
    client, sessions, account_ids, tokens = rescue_api
    donation_id = publish(client, tokens)
    match(client, tokens, donation_id)
    with sessions() as db:
        db.get(User, account_ids['ngo']).is_active = False
        db.commit()
    assert client.get('/api/pickups', headers=tokens['volunteer']).json()['total'] == 0
    assert client.post(f'/api/pickups/{donation_id}/claim', headers=tokens['volunteer']).status_code == 409


def test_openapi_documents_core_responses_without_internal_account_fields(rescue_api):
    client, _, _, _ = rescue_api
    specification = client.get('/openapi.json').json()
    paths = specification['paths']
    cases = [('/api/auth/login', 'post', 'AuthOut'), ('/api/auth/me', 'get', 'UserOut'),
             ('/api/donations', 'get', 'DonationPage'), ('/api/pickups', 'get', 'DonationPage')]
    for path, method, model in cases:
        schema = paths[path][method]['responses']['200']['content']['application/json']['schema']
        assert schema['$ref'].endswith('/' + model)
    models = specification['components']['schemas']
    assert 'password_hash' not in models['UserOut']['properties']
    assert 'verification_document_id' not in models['ParticipantProfileOut']['properties']
