"""Private object storage. File keys are generated here, never accepted from clients."""

import io
import re
import uuid
import warnings
from pathlib import Path
from typing import Protocol

from fastapi import HTTPException
from PIL import Image, UnidentifiedImageError

from app.config import get_settings


class ObjectStorage(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def delete(self, key: str) -> None: ...


class LocalStorage:
    def __init__(self, directory: str):
        self.root = Path(directory).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, key: str) -> Path:
        target = (self.root / key).resolve()
        if target.parent != self.root:
            raise ValueError("Invalid storage key")
        return target

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.path(key).write_bytes(data)

    def delete(self, key: str) -> None:
        self.path(key).unlink(missing_ok=True)


class S3Storage:
    def __init__(self):
        import boto3

        settings = get_settings()
        if not settings.s3_bucket:
            raise RuntimeError("S3_BUCKET is required for S3 storage")
        self.bucket = settings.s3_bucket
        kwargs = {"region_name": settings.s3_region}
        if settings.s3_endpoint_url:
            kwargs["endpoint_url"] = settings.s3_endpoint_url
        if settings.s3_access_key_id and settings.s3_secret_access_key:
            kwargs["aws_access_key_id"] = settings.s3_access_key_id
            kwargs["aws_secret_access_key"] = settings.s3_secret_access_key
        self.client = boto3.client("s3", **kwargs)

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def download_url(self, key: str, filename: str, content_type: str, attachment: bool = False) -> str:
        disposition = "attachment" if attachment else "inline"
        return self.client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "ResponseContentType": content_type,
                "ResponseContentDisposition": f'{disposition}; filename="{filename}"',
                "ResponseCacheControl": "private, no-store",
            },
            ExpiresIn=60,
        )


class VercelBlobStorage:
    """Private Vercel Blob storage accessed only through the authenticated API."""

    def __init__(self):
        from vercel.blob import sync as blob
        from vercel.blob.errors import BlobNotFoundError

        settings = get_settings()
        if not settings.blob_read_write_token:
            raise RuntimeError("BLOB_READ_WRITE_TOKEN is required for Vercel Blob storage")
        self.blob = blob
        self.not_found_error = BlobNotFoundError

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.blob.put_blob(
            key,
            data,
            access="private",
            content_type=content_type,
            cache_control_max_age=0,
        )

    def delete(self, key: str) -> None:
        self.blob.delete_blob(key)

    def exists(self, key: str) -> bool:
        try:
            self.blob.head_blob(key)
            return True
        except self.not_found_error:
            return False

    def read(self, key: str) -> bytes:
        return self.blob.get_blob(key, access="private").body


def get_storage() -> LocalStorage | S3Storage | VercelBlobStorage:
    settings = get_settings()
    if settings.storage_backend == "s3":
        return S3Storage()
    if settings.storage_backend == "vercel_blob":
        return VercelBlobStorage()
    if settings.app_env == "production":
        raise RuntimeError("Production uploads require Vercel Blob or S3-compatible storage")
    return LocalStorage(settings.upload_dir)


def validate_upload(data: bytes, filename: str, purpose: str, declared_type: str | None) -> tuple[str, str, bytes]:
    """Validate actual content and re-encode images to remove metadata and trailing data."""
    settings = get_settings()
    if not data:
        raise HTTPException(400, "The uploaded file is empty")
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(413, "The file exceeds the upload size limit")
    name = re.sub(r"[^a-zA-Z0-9._-]", "_", Path(filename.replace("\\", "/")).name)[:120] or "upload"
    extension = Path(name).suffix.lower()
    if purpose == "VERIFICATION" and extension == ".pdf":
        if declared_type not in {"application/pdf", "application/octet-stream", None}:
            raise HTTPException(400, "File type does not match the uploaded document")
        if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]:
            raise HTTPException(400, "Invalid PDF document")
        return f"{uuid.uuid4().hex}.pdf", "application/pdf", data
    expected = {".jpg": ("JPEG", "image/jpeg"), ".jpeg": ("JPEG", "image/jpeg"), ".png": ("PNG", "image/png"), ".webp": ("WEBP", "image/webp")}
    if extension not in expected:
        raise HTTPException(400, "Use a JPEG, PNG, or WebP image, or a PDF for verification")
    image_format, content_type = expected[extension]
    if declared_type not in {content_type, "application/octet-stream", None}:
        raise HTTPException(400, "File type does not match the uploaded image")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data), formats=[image_format]) as candidate:
                if candidate.format != image_format:
                    raise ValueError("Image extension mismatch")
                if candidate.width * candidate.height > 25_000_000:
                    raise ValueError("Image is too large")
                candidate.verify()
            with Image.open(io.BytesIO(data), formats=[image_format]) as candidate:
                candidate.load()
                cleaned = io.BytesIO()
                if image_format == "JPEG":
                    candidate.convert("RGB").save(cleaned, format="JPEG", quality=90)
                else:
                    candidate.save(cleaned, format=image_format)
                payload = cleaned.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(400, "Invalid image or excessive image dimensions") from None
    if len(payload) > settings.max_upload_bytes:
        raise HTTPException(413, "The processed image exceeds the upload size limit")
    return f"{uuid.uuid4().hex}{extension}", content_type, payload
