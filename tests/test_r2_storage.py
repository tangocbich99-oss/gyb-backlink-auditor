from __future__ import annotations

import io
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.integrations.r2_storage import StorageService, parse_r2_uri


class _FakeS3Client:
    def __init__(self) -> None:
        self.objects = {}

    def put_object(self, Bucket: str, Key: str, Body: bytes, ContentType: str) -> None:
        self.objects[(Bucket, Key)] = (Body, ContentType)

    def get_object(self, Bucket: str, Key: str) -> dict:
        data, _ = self.objects[(Bucket, Key)]
        return {"Body": io.BytesIO(data)}

    def generate_presigned_url(self, ClientMethod: str, Params: dict, ExpiresIn: int) -> str:
        return f"https://fake-r2.example.com/{Params['Bucket']}/{Params['Key']}?method={ClientMethod}&exp={ExpiresIn}"


def test_r2_storage_service_and_local_fallback(tmp_path: Path) -> None:
    # 1) Local fallback when R2 is not configured
    settings.storage_dir = tmp_path / "local_storage"
    local_svc = StorageService()
    assert local_svc.is_r2_active is False
    local_path = local_svc.upload_bytes("exports/p1/test.txt", b"hello-local", "text/plain")
    assert Path(local_path).exists()
    assert local_svc.download_bytes(local_path) == b"hello-local"

    # 2) Mocked Cloudflare R2 S3 client
    fake_s3 = _FakeS3Client()
    r2_svc = StorageService(s3_client=fake_s3, bucket_name="gyb-auditor-bucket")
    assert r2_svc.is_r2_active is True

    uri = r2_svc.upload_bytes("exports/p1/disavow.txt", b"https://spam.xyz/1\n", "text/plain")
    assert uri == "r2://gyb-auditor-bucket/exports/p1/disavow.txt"
    assert parse_r2_uri(uri) == ("gyb-auditor-bucket", "exports/p1/disavow.txt")
    assert r2_svc.download_bytes(uri) == b"https://spam.xyz/1\n"

    put_url = r2_svc.generate_presigned_put_url("imports/p1/raw.csv")
    assert "put_object" in put_url
    get_url = r2_svc.generate_presigned_get_url(uri, filename="disavow.txt")
    assert "get_object" in get_url
