"""Local account setup. Passwords are collected privately, never as command arguments."""

import argparse
from datetime import timedelta
from getpass import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.database import SessionLocal
from app.models import Donation, DonorProfile, FoodCategory, NGOProfile, Role, User, VolunteerProfile
from app.security import hash_password
from app.services.workflow import audit, utcnow


def read_password() -> str:
    password = getpass('Password (10–128 characters): ')
    if not 10 <= len(password) <= 128:
        raise ValueError('Password must contain between 10 and 128 characters.')
    if password != getpass('Confirm password: '):
        raise ValueError('Passwords do not match.')
    return password


def require_migrations(db):
    if set(db.scalars(select(Role.name))) != {'DONOR', 'NGO', 'VOLUNTEER', 'ADMIN'}:
        raise ValueError('Database setup is incomplete. Run alembic upgrade head first.')


def create_admin(db, *, email: str, name: str, password: str) -> User:
    email = str(TypeAdapter(EmailStr).validate_python(email.strip())).lower()
    name = name.strip()
    if not 2 <= len(name) <= 120:
        raise ValueError('Name must contain between 2 and 120 characters.')
    if not 10 <= len(password) <= 128:
        raise ValueError('Password must contain between 10 and 128 characters.')
    require_migrations(db)
    if db.scalar(select(User).where(User.email == email)):
        raise ValueError('An account with this email already exists; no changes were made.')
    admin = User(name=name, email=email, role='ADMIN', phone='', password_hash=hash_password(password))
    db.add(admin)
    db.flush()
    audit(db, admin.id, 'ADMIN_CREATED', 'user', admin.id, {'source': 'cli'})
    return admin


DEMO_EMAILS = {'DONOR': 'demo.donor@example.org', 'NGO': 'demo.ngo@example.org', 'VOLUNTEER': 'demo.volunteer@example.org'}


def seed_demo(db, *, password: str) -> bool:
    if settings.app_env != 'development':
        raise ValueError('Demo data can only be created with APP_ENV=development.')
    if not 10 <= len(password) <= 128:
        raise ValueError('Password must contain between 10 and 128 characters.')
    require_migrations(db)
    existing = list(db.scalars(select(User).where(User.email.in_(DEMO_EMAILS.values()))))
    if existing:
        if len(existing) == 3 and all(DEMO_EMAILS.get(user.role) == user.email for user in existing):
            return False
        raise ValueError('A demo email is already in use. No existing accounts were changed.')
    category = db.scalar(select(FoodCategory).where(FoodCategory.is_active.is_(True)).order_by(FoodCategory.name))
    if category is None:
        raise ValueError('An active food category is required before seeding a demo.')
    users = {}
    for role, email in DEMO_EMAILS.items():
        user = User(name=f'Sample {role.title()}', email=email, role=role, phone='0000000000', password_hash=hash_password(password))
        users[role] = user
        db.add(user)
    users['DONOR'].donor_profile = DonorProfile(organization_name='Sample Community Kitchen', address='Sample kitchen, Pune', city='Pune', latitude=18.5204, longitude=73.8567)
    users['NGO'].ngo_profile = NGOProfile(organization_name='Sample Food Rescue NGO', registration_number='SAMPLE-NOT-A-REAL-NGO', contact_person='Sample Coordinator', address='Sample community centre, Pune', city='Pune', district='Pune', state='Maharashtra', pincode='411001', description='Local demonstration data only.', daily_capacity=100, required_categories=[category.name], latitude=18.53, longitude=73.86, verification_status='VERIFIED', verification_reason='Development-only sample organization', verified_at=utcnow())
    users['VOLUNTEER'].volunteer_profile = VolunteerProfile(address='Sample volunteer area, Pune', city='Pune', district='Pune', vehicle_type='Bicycle', availability='Sample daytime availability', service_area='Pune', latitude=18.52, longitude=73.85)
    db.flush()
    now = utcnow()
    donation = Donation(donor_id=users['DONOR'].id, title='Sample donation for local demonstration', category=category.name, food_type='Sample food', quantity_kg=10, servings=20, prepared_at=now - timedelta(minutes=30), expires_at=now + timedelta(hours=6), dietary_type='VEGETARIAN', description='Sample data. Use this listing to try the donation workflow locally.', pickup_address='Sample kitchen, Pune', city='Pune', latitude=18.5204, longitude=73.8567, pickup_start=now, pickup_end=now + timedelta(hours=4), safety_confirmed=True)
    db.add(donation)
    db.flush()
    audit(db, users['DONOR'].id, 'DEMO_SEEDED', 'donation', donation.id, {'sample_data': True})
    return True


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    admin = commands.add_parser('create-admin', help='Create a new administrator with a privately entered password')
    admin.add_argument('--email', required=True)
    admin.add_argument('--name', default='Platform Admin')
    commands.add_parser('seed-demo', help='Add labeled local demo accounts and one donation (development only)')
    args = parser.parse_args(argv)
    try:
        if args.command == 'seed-demo' and settings.app_env != 'development':
            raise ValueError('Demo data can only be created with APP_ENV=development.')
        password = read_password()
        with SessionLocal.begin() as db:
            if args.command == 'create-admin':
                create_admin(db, email=args.email, name=args.name, password=password)
                message = 'Administrator created.'
            else:
                created = seed_demo(db, password=password)
                message = ('Sample accounts created: ' + ', '.join(DEMO_EMAILS.values())) if created else 'Sample accounts already exist; no changes were made.'
        print(message)
        return 0
    except (ValueError, ValidationError) as exc:
        print(f'Setup failed: {exc}')
    except SQLAlchemyError:
        print('Database setup failed. Check database connectivity and run alembic upgrade head.')
    except (EOFError, KeyboardInterrupt):
        print('\nSetup cancelled.')
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
