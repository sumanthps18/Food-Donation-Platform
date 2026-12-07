"""Boundary contracts beyond the basic rescue happy path."""

from datetime import timedelta

from app.models import Donation, User
from app.services.workflow import utcnow
from test_core import match, publish, rescue_api  # noqa: F401


def test_pending_requests_are_visible_only_to_their_author_and_donor(rescue_api):
    client, _, account_ids, tokens = rescue_api
    donation_id = publish(client, tokens)
    endpoint = f'/api/donations/{donation_id}'
    for account, message in [('ngo', 'Private request from first NGO'), ('other_ngo', 'Private request from second NGO')]:
        response = client.post(endpoint + '/requests', headers=tokens[account], json={'message': message})
        assert response.status_code == 201, response.text
    for account in ['ngo', 'other_ngo']:
        details = client.get(endpoint, headers=tokens[account]).json()
        assert len(details['requests']) == 1
        assert details['requests'][0]['ngo_id'] == account_ids[account]
        assert details['pickup'] is None
        assert details['events'] == []
        assert 'pickup_address' not in details
    donor_details = client.get(endpoint, headers=tokens['donor']).json()
    assert len(donor_details['requests']) == 2
    assert client.get(endpoint, headers=tokens['outsider']).json()['requests'] == []


def test_openapi_marks_private_operations_as_bearer_authenticated(rescue_api):
    client, _, _, _ = rescue_api
    specification = client.get('/openapi.json').json()
    bearer = specification['components']['securitySchemes']['HTTPBearer']
    assert bearer == {'type': 'http', 'scheme': 'bearer'}
    for path, method in [
        ('/api/auth/me', 'get'),
        ('/api/users/me', 'patch'),
        ('/api/donations', 'post'),
        ('/api/donations/{donation_id}/requests', 'post'),
        ('/api/pickups/{donation_id}/claim', 'post'),
    ]:
        operation = specification['paths'][path][method]
        assert {'HTTPBearer': []} in operation['security']
        assert operation['responses']['200' if method != 'post' or path.endswith('/claim') else '201']['content']['application/json']['schema']
    assert not specification['paths']['/api/auth/register']['post'].get('security')
    assert not specification['paths']['/api/auth/login']['post'].get('security')


def test_recommended_search_combines_filters_before_count_and_pagination(rescue_api):
    client, sessions, _, tokens = rescue_api
    now = utcnow()
    target = publish(client, tokens, title='Shared vegan lunch', servings=60, dietary_type='VEGAN')
    publish(client, tokens, title='Shared vegetarian lunch', servings=60)
    publish(client, tokens, title='Shared vegan snack', servings=5, dietary_type='VEGAN')
    publish(client, tokens, title='Shared distant lunch', servings=60, dietary_type='VEGAN', latitude=19.52)
    publish(client, tokens, title='Shared different-city lunch', servings=60, dietary_type='VEGAN', city='Mumbai')
    closed = publish(client, tokens, title='Shared closed-window lunch', servings=60, dietary_type='VEGAN')
    with sessions() as db:
        db.get(Donation, closed).pickup_end = now - timedelta(minutes=1)
        db.commit()
    response = client.get('/api/donations', headers=tokens['ngo'], params={
        'q': 'Shared', 'sort': 'recommended', 'dietary_type': 'VEGAN',
        'city': 'Pune', 'category': 'Cooked meals', 'min_servings': 20,
        'max_distance_km': 10, 'max_hours': 5, 'page_size': 1,
    })
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['total'] == 1
    assert [item['id'] for item in result['items']] == [target]
    assert 0 <= result['items'][0]['match_score'] <= 100


def test_radius_search_requires_profile_coordinates(rescue_api):
    client, sessions, account_ids, tokens = rescue_api
    publish(client, tokens)
    with sessions() as db:
        profile = db.get(User, account_ids['ngo']).ngo_profile
        profile.latitude = None
        profile.longitude = None
        db.commit()
    response = client.get('/api/donations', headers=tokens['ngo'], params={'max_distance_km': 10})
    assert response.status_code == 422
    assert 'coordinates' in response.json()['detail']
    unfiltered = client.get('/api/ngos/recommendations', headers=tokens['ngo'])
    assert unfiltered.status_code == 200
    assert unfiltered.json()['items'][0]['distance_km'] is None


def test_destination_suspension_blocks_collection_without_losing_assignment(rescue_api):
    client, sessions, account_ids, tokens = rescue_api
    donation_id = publish(client, tokens)
    match(client, tokens, donation_id)
    endpoint = f'/api/pickups/{donation_id}'
    assert client.post(endpoint + '/claim', headers=tokens['volunteer']).status_code == 200
    with sessions() as db:
        db.get(User, account_ids['ngo']).is_active = False
        db.commit()
    result = client.post(endpoint + '/transition', headers=tokens['volunteer'], json={'status': 'PICKED_UP'})
    assert result.status_code == 409
    with sessions() as db:
        donation = db.get(Donation, donation_id)
        assert donation.status == 'VOLUNTEER_ACCEPTED'
        assert donation.volunteer_id == account_ids['volunteer']
        assert donation.pickup.picked_up_at is None
    released = client.post(endpoint + '/cancel', headers=tokens['volunteer'], json={'reason': 'Destination suspended; awaiting administrator review'})
    assert released.status_code == 200
    assert released.json()['volunteer_id'] is None
    assert client.get('/api/pickups', headers=tokens['other_volunteer']).json()['total'] == 0
