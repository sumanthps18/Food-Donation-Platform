"""Check fresh-install migrations and local setup without touching configured data."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session

from app import cli
from app.config import settings
from app.database import Base
from app.models import AuditLog, Donation, FoodCategory, Role, User
from app.security import verify_password

REQUIRED_CATEGORIES = {
    'Cooked meals', 'Rice', 'Bread', 'Fruits', 'Vegetables',
    'Packaged food', 'Bakery', 'Dairy', 'Beverages', 'Other',
}


@pytest.fixture
def installed_database(tmp_path, monkeypatch):
    database_url = f'sqlite:///{(tmp_path / "setup-test.db").as_posix()}'
    monkeypatch.setattr(settings, 'database_url', database_url)
    backend_dir = Path(__file__).resolve().parents[1]
    config = Config(str(backend_dir / 'alembic.ini'))
    config.set_main_option('script_location', str(backend_dir / 'migrations'))
    command.upgrade(config, 'head')
    engine = create_engine(database_url)
    try:
        yield engine, config
    finally:
        engine.dispose()


def test_migration_creates_reference_data_and_matches_models(installed_database):
    engine, config = installed_database
    with Session(engine) as db:
        assert set(db.scalars(select(Role.name))) == {'DONOR', 'NGO', 'VOLUNTEER', 'ADMIN'}
        assert set(db.scalars(select(FoodCategory.name).where(FoodCategory.is_active.is_(True)))) == REQUIRED_CATEGORIES
        assert list(db.scalars(select(User))) == []
    assert set(Base.metadata.tables).issubset(inspect(engine).get_table_names())
    command.check(config)
    command.downgrade(config, 'base')
    assert inspect(engine).get_table_names() == ['alembic_version']
    command.upgrade(config, 'head')
    with Session(engine) as db:
        assert set(db.scalars(select(FoodCategory.name).where(FoodCategory.is_active.is_(True)))) == REQUIRED_CATEGORIES


def test_category_migration_preserves_existing_catalog_and_donations(installed_database, monkeypatch):
    engine, config = installed_database
    monkeypatch.setattr(settings, 'app_env', 'development')
    # Migration downgrades deliberately retain catalog data already in use.
    with Session(engine) as db, db.begin():
        legacy = db.scalar(select(FoodCategory).where(FoodCategory.name == 'Fruits and vegetables'))
        assert legacy and not legacy.is_active
        db.add(FoodCategory(name='Community special', is_active=True))
        assert cli.seed_demo(db, password='Private demo password')
        db.flush()
        donation = db.scalar(select(Donation))
        donation.category = legacy.name
        donation_id = donation.id
    command.downgrade(config, '0001')
    command.upgrade(config, 'head')
    with Session(engine) as db:
        assert db.get(Donation, donation_id).category == 'Fruits and vegetables'
        assert db.scalar(select(FoodCategory).where(FoodCategory.name == 'Community special')).is_active
        assert REQUIRED_CATEGORIES.issubset(set(db.scalars(select(FoodCategory.name))))


def test_create_admin_hashes_password_and_never_overwrites_account(installed_database):
    engine, _ = installed_database
    with Session(engine) as db, db.begin():
        admin = cli.create_admin(db, email='ADMIN@example.org', name='  Local Admin  ', password='Private setup password')
        assert admin.email == 'admin@example.org'
        assert admin.name == 'Local Admin'
        assert admin.role == 'ADMIN'
        assert verify_password('Private setup password', admin.password_hash)
    with Session(engine) as db, db.begin():
        with pytest.raises(ValueError, match='already exists'):
            cli.create_admin(db, email='admin@example.org', name='Changed Name', password='Different password')
        assert db.scalar(select(User)).name == 'Local Admin'
        assert db.scalar(select(AuditLog)).action == 'ADMIN_CREATED'


def test_demo_is_labeled_idempotent_and_production_is_blocked(installed_database, monkeypatch):
    engine, _ = installed_database
    monkeypatch.setattr(settings, 'app_env', 'production')
    with Session(engine) as db, db.begin():
        with pytest.raises(ValueError, match='development'):
            cli.seed_demo(db, password='Private demo password')
        assert list(db.scalars(select(User))) == []
    monkeypatch.setattr(settings, 'app_env', 'development')
    with Session(engine) as db, db.begin():
        assert cli.seed_demo(db, password='Private demo password') is True
    with Session(engine) as db, db.begin():
        assert cli.seed_demo(db, password='Another demo password') is False
        users = list(db.scalars(select(User)))
        assert len(users) == 3
        assert all(user.name.startswith('Sample ') for user in users)
        assert all(verify_password('Private demo password', user.password_hash) for user in users)
        assert db.scalar(select(Donation)).title.startswith('Sample ')


def test_demo_production_cli_does_not_prompt(monkeypatch, capsys):
    monkeypatch.setattr(settings, 'app_env', 'production')
    monkeypatch.setattr(cli, 'read_password', lambda: pytest.fail('Production demo must be rejected before prompting'))
    assert cli.main(['seed-demo']) == 1
    assert 'development' in capsys.readouterr().out


def test_password_prompt_confirms_without_trimming(monkeypatch):
    answers = iter(['  a secret password  ', '  a secret password  '])
    monkeypatch.setattr(cli, 'getpass', lambda _: next(answers))
    assert cli.read_password() == '  a secret password  '
    answers = iter(['Private password', 'Not the same password'])
    with pytest.raises(ValueError, match='do not match'):
        cli.read_password()
