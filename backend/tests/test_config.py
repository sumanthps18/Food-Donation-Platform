"""Check deployment configuration with fake values, without dotenv files."""

import pytest
from pydantic import ValidationError

from app.config import Settings


@pytest.fixture(autouse=True)
def isolated_settings_environment(monkeypatch):
    # Tests must not depend on credentials or settings inherited from the shell.
    for name in Settings.model_fields:
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.upper(), raising=False)


def production_settings(**changes):
    values = {
        'app_env': 'production',
        'database_url': 'postgresql://fake-user:fake-database-password@db.invalid/second_serve',
        'secret_key': 'fake-signing-secret-never-use-in-production',
        'storage_backend': 's3',
        's3_bucket': 'fake-private-bucket',
        'cors_origins': ['https://frontend.invalid'],
        'allowed_hosts': ['backend.invalid'],
    }
    values.update(changes)
    return Settings(_env_file=None, **values)


@pytest.mark.parametrize('endpoint', [
    'https://fake-account.r2.cloudflarestorage.com',
    'https://fake-account.r2.cloudflarestorage.com/',
])
def test_valid_r2_configuration_preserves_explicit_credentials(endpoint):
    settings = production_settings(
        s3_endpoint_url=endpoint,
        s3_access_key_id='fake-access-key',
        s3_secret_access_key='fake-storage-secret',
    )
    assert settings.s3_region == 'auto'
    assert settings.s3_endpoint_url == endpoint
    assert settings.s3_access_key_id == 'fake-access-key'
    assert settings.s3_secret_access_key == 'fake-storage-secret'
    assert settings.database_url.startswith('postgresql+psycopg://')


def test_aws_default_credential_chain_remains_supported():
    settings = production_settings(s3_region='us-east-1')
    assert settings.s3_endpoint_url is None
    assert settings.s3_access_key_id == settings.s3_secret_access_key == ''


def test_valid_vercel_blob_production_configuration_requires_private_token():
    settings = production_settings(
        storage_backend='vercel_blob',
        blob_read_write_token='fake-vercel-blob-token',
    )
    assert settings.storage_backend == 'vercel_blob'
    assert settings.blob_read_write_token == 'fake-vercel-blob-token'


def test_vercel_blob_production_configuration_requires_token():
    with pytest.raises(ValidationError, match='BLOB_READ_WRITE_TOKEN'):
        production_settings(storage_backend='vercel_blob')


def test_production_rejects_local_file_storage():
    with pytest.raises(ValidationError, match='private Vercel Blob or S3-compatible storage'):
        production_settings(storage_backend='local')


@pytest.mark.parametrize('environment', ['development', 'production'])
@pytest.mark.parametrize('credentials', [
    {'s3_access_key_id': 'fake-access-key'},
    {'s3_secret_access_key': 'fake-storage-secret'},
])
def test_partial_s3_credentials_fail_instead_of_silently_falling_back(environment, credentials):
    with pytest.raises(ValidationError, match='must both be set or both omitted'):
        production_settings(app_env=environment, **credentials)


@pytest.mark.parametrize('endpoint', [
    'http://storage.invalid',
    'https://fake-user:fake-password@storage.invalid',
    'https://storage.invalid/bucket',
    'https://storage.invalid?token=fake-token',
    'https://storage.invalid#fragment',
    'https://',
    'https://[invalid',
    'https://storage.invalid:not-a-port',
    'https://storage.invalid\n',
])
def test_production_rejects_non_https_or_unclean_storage_endpoints(endpoint):
    with pytest.raises(ValidationError, match='clean HTTPS endpoint'):
        production_settings(s3_endpoint_url=endpoint)


def test_local_development_keeps_local_storage_defaults():
    settings = Settings(_env_file=None)
    assert settings.app_env == 'development'
    assert settings.storage_backend == 'local'
    assert settings.database_url == 'sqlite:///./secondserve.db'
    assert len(settings.secret_key) >= 32


def test_development_allows_http_storage_emulators():
    settings = production_settings(
        app_env='development',
        s3_endpoint_url='http://127.0.0.1:9000',
        s3_access_key_id='fake-access-key',
        s3_secret_access_key='fake-storage-secret',
    )
    assert settings.s3_endpoint_url == 'http://127.0.0.1:9000'


@pytest.mark.parametrize('invalid_values,expected_message', [
    ({'secret_key': 'fake-short-secret'}, 'SECRET_KEY'),
    ({'s3_access_key_id': 'fake-lone-access-key'}, 'must both be set'),
    ({'s3_endpoint_url': 'https://fake-user:fake-endpoint-password@storage.invalid'}, 'clean HTTPS endpoint'),
    ({'access_token_minutes': 'fake-field-input-secret'}, 'valid integer'),
])
def test_validation_errors_do_not_print_secret_inputs(invalid_values, expected_message):
    with pytest.raises(ValidationError) as error:
        production_settings(**invalid_values)
    for rendered in (str(error.value), repr(error.value)):
        assert expected_message in rendered
        assert 'input_value=' not in rendered
        assert 'fake-database-password' not in rendered
        assert 'fake-signing-secret' not in rendered
        for value in invalid_values.values():
            assert value not in rendered
