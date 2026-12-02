from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Tuple

import boto3
from botocore.config import Config

from app.core.config import settings


def parse_r2_uri(uri: str) -> Tuple[str, str]:
    """Parse 'r2://bucket/key' into (bucket, key)."""
    if not uri.startswith("r2://"):
        raise ValueError(f"Not an r2:// URI: {uri}")
    without_scheme = uri[len("r2://") :]
    bucket, _, key = without_scheme.partition("/")
    if not bucket or not key:
        raise ValueError(f"Invalid r2:// URI: {uri}")
    return bucket, key


class StorageService:
    """
    Unified Object Storage adapter:
    - Uses Cloudflare R2 (S3-compatible, S3v4, region='auto') when R2_* env vars are configured.
    - Falls back to local filesystem (settings.storage_dir) when R2 is unconfigured.
    """

    def __init__(self, s3_client: Optional[Any] = None, bucket_name: Optional[str] = None) -> None:
        self._s3_client = s3_client
        self._bucket_name = bucket_name or settings.r2_bucket_name

    @property
    def is_r2_active(self) -> bool:
        return self._s3_client is not None or settings.r2_enabled

    def _client(self) -> Any:
        if self._s3_client is not None:
            return self._s3_client
        if not settings.r2_enabled:
            raise RuntimeError("Cloudflare R2 is not configured")
        self._s3_client = boto3.client(
            "s3",
            endpoint_url=settings.resolved_r2_endpoint,
            aws_access_key_id=settings.r2_access_key_id,
            aws_secret_access_key=settings.r2_secret_access_key,
            region_name="auto",
            config=Config(signature_version="s3v4"),
        )
        return self._s3_client

    def upload_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        clean_key = key.lstrip("/")
        if self.is_r2_active:
            self._client().put_object(
                Bucket=self._bucket_name,
                Key=clean_key,
                Body=data,
                ContentType=content_type,
            )
            return f"r2://{self._bucket_name}/{clean_key}"

        local_path = settings.storage_dir / clean_key
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(data)
        return str(local_path)

    def download_bytes(self, uri_or_path: str) -> bytes:
        if uri_or_path.startswith("r2://"):
            bucket, key = parse_r2_uri(uri_or_path)
            resp = self._client().get_object(Bucket=bucket, Key=key)
            return bytes(resp["Body"].read())
        return Path(uri_or_path).read_bytes()

    def generate_presigned_put_url(
        self,
        key: str,
        content_type: str = "text/csv",
        expires_in: int = 900,
    ) -> str:
        clean_key = key.lstrip("/")
        return str(
            self._client().generate_presigned_url(
                "put_object",
                Params={
                    "Bucket": self._bucket_name,
                    "Key": clean_key,
                    "ContentType": content_type,
                },
                ExpiresIn=expires_in,
            )
        )

    def generate_presigned_get_url(
        self,
        uri_or_key: str,
        filename: str,
        expires_in: int = 900,
    ) -> str:
        if uri_or_key.startswith("r2://"):
            bucket, key = parse_r2_uri(uri_or_key)
        else:
            bucket, key = self._bucket_name, uri_or_key.lstrip("/")

        return str(
            self._client().generate_presigned_url(
                "get_object",
                Params={
                    "Bucket": bucket,
                    "Key": key,
                    "ResponseContentDisposition": f'attachment; filename="{filename}"',
                },
                ExpiresIn=expires_in,
            )
        )
