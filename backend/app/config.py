from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit
import secrets
import tempfile

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file='.env', env_file_encoding='utf-8', extra='ignore',
        hide_input_in_errors=True,
    )

    app_env: Literal['development', 'test', 'production'] = 'development'
    database_url: str = 'sqlite:///./secondserve.db'
    secret_key: str = ''
    access_token_minutes: int = Field(default=60, ge=5, le=1440)
    cors_origins: list[str] = ['http://localhost:5173', 'http://127.0.0.1:5173']
    allowed_hosts: list[str] = ['localhost', '127.0.0.1', 'testserver']
    storage_backend: Literal['local', 's3', 'vercel_blob'] = 'local'
    upload_dir: str = str(Path(tempfile.gettempdir()) / 'secondserve-uploads')
    max_upload_bytes: int = Field(default=5 * 1024 * 1024, ge=1024, le=25 * 1024 * 1024)
    s3_bucket: str = ''
    s3_region: str = 'auto'
    s3_endpoint_url: str | None = None
    s3_access_key_id: str = ''
    s3_secret_access_key: str = ''
    blob_read_write_token: str = ''
    expiry_interval_seconds: int = Field(default=60, ge=10, le=3600)

    @field_validator('database_url')
    @classmethod
    def normalize_database(cls, value):
        if value.startswith('postgres://'):
            return value.replace('postgres://', 'postgresql+psycopg://', 1)
        if value.startswith('postgresql://'):
            return value.replace('postgresql://', 'postgresql+psycopg://', 1)
        return value

    @model_validator(mode='after')
    def validate_production(self):
        if self.storage_backend == 's3' and bool(self.s3_access_key_id) != bool(self.s3_secret_access_key):
            raise ValueError('S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY must both be set or both omitted')
        if self.app_env == 'production':
            if len(self.secret_key) < 32:
                raise ValueError('Production SECRET_KEY must have at least 32 random characters')
            if not self.database_url.startswith('postgresql'):
                raise ValueError('Production requires PostgreSQL')
            if self.storage_backend == 's3' and not self.s3_bucket:
                raise ValueError('Production S3 storage requires S3_BUCKET')
            if self.storage_backend == 'vercel_blob' and not self.blob_read_write_token:
                raise ValueError('Production Vercel Blob storage requires BLOB_READ_WRITE_TOKEN')
            if self.storage_backend == 'local':
                raise ValueError('Production requires private Vercel Blob or S3-compatible storage')
            if self.storage_backend == 's3' and self.s3_endpoint_url:
                try:
                    endpoint = urlsplit(self.s3_endpoint_url)
                    endpoint.port  # Reject malformed or out-of-range ports.
                    valid_endpoint = (
                        endpoint.scheme == 'https' and endpoint.hostname
                        and '*' not in endpoint.hostname
                        and endpoint.username is None and endpoint.password is None
                        and endpoint.path in ('', '/')
                        and '?' not in self.s3_endpoint_url and '#' not in self.s3_endpoint_url
                        and '\\' not in self.s3_endpoint_url
                        and not any(character.isspace() or ord(character) < 32 for character in self.s3_endpoint_url)
                    )
                except ValueError:
                    valid_endpoint = False
                if not valid_endpoint:
                    raise ValueError('Production S3_ENDPOINT_URL must be a clean HTTPS endpoint without credentials, a path, query or fragment')
            origins = [urlsplit(origin) for origin in self.cors_origins]
            if not origins or any(
                origin.scheme != 'https' or not origin.hostname or
                '*' in origin.netloc or origin.username or origin.password or
                origin.path or origin.query or origin.fragment
                for origin in origins
            ):
                raise ValueError('Production CORS origins must be explicit HTTPS origins')
            if not self.allowed_hosts or any('*' in host or '/' in host or not host.strip() for host in self.allowed_hosts):
                raise ValueError('Production allowed hosts must be explicit')
        if not self.secret_key:
            self.secret_key = secrets.token_urlsafe(48)
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
