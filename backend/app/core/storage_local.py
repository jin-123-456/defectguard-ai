"""Local filesystem storage (alternative to MinIO/S3 for development)."""

import os
import shutil
from io import BytesIO
from typing import BinaryIO, Union


class LocalStorage:
    """Simple local filesystem storage for development.

    Stores files under ./uploads/ directory with the same API as StorageService.
    """

    def __init__(self, base_dir: str = "./uploads"):
        self.base_dir = os.path.abspath(base_dir)
        os.makedirs(self.base_dir, exist_ok=True)

    def ensure_bucket(self, bucket_name=None) -> None:
        os.makedirs(self.base_dir, exist_ok=True)

    def upload_file(
        self, file_data, object_key: str, content_type: str = "application/octet-stream"
    ) -> str:
        """Save file to local filesystem. Returns URL path."""
        filepath = os.path.join(self.base_dir, object_key)
        os.makedirs(os.path.dirname(filepath), exist_ok=True)

        if isinstance(file_data, (bytes, bytearray)):
            with open(filepath, "wb") as f:
                f.write(file_data)
        else:
            with open(filepath, "wb") as f:
                shutil.copyfileobj(file_data, f)

        return f"/uploads/{object_key}"

    def download_file(self, object_key: str) -> bytes:
        """Read file from local filesystem."""
        filepath = os.path.join(self.base_dir, object_key)
        with open(filepath, "rb") as f:
            return f.read()

    def delete_file(self, object_key: str) -> None:
        filepath = os.path.join(self.base_dir, object_key)
        if os.path.exists(filepath):
            os.remove(filepath)

    def get_public_url(self, object_key: str) -> str:
        return f"/uploads/{object_key}"

    def generate_presigned_url(self, object_key: str, expires_in: int = 3600) -> str:
        return f"/uploads/{object_key}"


_storage_instance = None


def get_local_storage() -> LocalStorage:
    global _storage_instance
    if _storage_instance is None:
        _storage_instance = LocalStorage()
    return _storage_instance


# Aliases for compatibility with code that imports from app.core.storage
StorageService = LocalStorage
get_storage = get_local_storage
