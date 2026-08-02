"""S3-compatible object storage abstraction (MinIO for dev, AWS S3 for prod)."""


from functools import lru_cache
from io import BytesIO
from typing import Optional, BinaryIO

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.config import get_settings

settings = get_settings()


class StorageService:
    """Abstract S3-compatible object storage operations."""

    def __init__(self):
        self.endpoint = settings.MINIO_ENDPOINT
        self.access_key = settings.MINIO_ACCESS_KEY
        self.secret_key = settings.MINIO_SECRET_KEY
        self.bucket = settings.MINIO_BUCKET
        self.secure = settings.MINIO_SECURE

        self._client = boto3.client(
            "s3",
            endpoint_url=f"{'https' if self.secure else 'http'}://{self.endpoint}",
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            config=Config(signature_version="s3v4"),
            region_name="us-east-1",
        )

    def ensure_bucket(self, bucket_name: Optional[str] = None) -> None:
        """Create bucket if it does not exist."""
        bucket = bucket_name or self.bucket
        try:
            self._client.head_bucket(Bucket=bucket)
        except ClientError:
            self._client.create_bucket(Bucket=bucket)

    def upload_file(
        self, file_data: bytes | BinaryIO, object_key: str, content_type: str = "application/octet-stream"
    ) -> str:
        """Upload a file and return its public URL."""
        if isinstance(file_data, bytes):
            file_data = BytesIO(file_data)

        self._client.upload_fileobj(
            file_data,
            self.bucket,
            object_key,
            ExtraArgs={"ContentType": content_type},
        )
        return self.get_public_url(object_key)

    def download_file(self, object_key: str) -> bytes:
        """Download a file and return its bytes."""
        buffer = BytesIO()
        self._client.download_fileobj(self.bucket, object_key, buffer)
        buffer.seek(0)
        return buffer.read()

    def delete_file(self, object_key: str) -> None:
        """Delete a file from storage."""
        self._client.delete_object(Bucket=self.bucket, Key=object_key)

    def get_public_url(self, object_key: str) -> str:
        """Generate a public URL for an object."""
        return f"{'https' if self.secure else 'http'}://{self.endpoint}/{self.bucket}/{object_key}"

    def generate_presigned_url(self, object_key: str, expires_in: int = 3600) -> str:
        """Generate a temporary presigned URL for secure access."""
        return self._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": object_key},
            ExpiresIn=expires_in,
        )


@lru_cache()
def get_storage() -> StorageService:
    """Return a cached StorageService instance."""
    return StorageService()
