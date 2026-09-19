import os
import socket
import time
from collections.abc import Generator
from datetime import datetime
from uuid import UUID

import aioboto3
import pytest
from botocore.exceptions import ClientError

from inat.storage import (
    S3Storage,
    SettingsStorageResolver,
    StorageConfig,
    StorageError,
    check_storage_config,
    object_key,
)

ACCESS_KEY = "rustfsadmin"
SECRET_KEY = "rustfsadmin"
KEY = "2026/09/12345678-1234-5678-1234-567812345678/file.pdf"


def _config(endpoint: str, bucket: str, **overrides) -> StorageConfig:
    return StorageConfig(
        bucket=bucket,
        endpoint=endpoint,
        access_key=ACCESS_KEY,
        secret_key=SECRET_KEY,
        path_style=True,
        **overrides,
    )


def _wait_for_port(port: int, timeout: int = 60) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("localhost", port), timeout=1):
                return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError(f"rustfs did not open port {port} within {timeout}s")


@pytest.fixture(scope="session")
def storage_endpoint() -> Generator[str, None, None]:
    # PREREQUISITE: the compose stack must be running (`docker compose up -d`)
    # so RustFS is listening on localhost:9000. We use the compose-managed
    # RustFS instead of a per-run testcontainers container, so interrupted
    # test runs don't leak orphaned rustfs containers.
    _wait_for_port(9000)
    yield "localhost:9000"


@pytest.fixture
async def s3_storage(container, storage_endpoint: str) -> S3Storage:
    platform = _config(storage_endpoint, "documents")
    for bucket in ("documents", "tenant-bucket"):
        async with aioboto3.Session(
            aws_access_key_id=ACCESS_KEY, aws_secret_access_key=SECRET_KEY
        ).client("s3", endpoint_url=f"http://{storage_endpoint}") as s3:
            try:
                await s3.create_bucket(Bucket=bucket)
            except ClientError as exc:
                if "BucketAlready" not in str(exc):
                    raise
    return S3Storage(SettingsStorageResolver(container.mongo, platform))


async def test_put_get_presign_roundtrip_with_platform_fallback(s3_storage, container) -> None:
    await container.mongo.tenant_db("org-cdt")["settings"].insert_one(
        {"_id": "tenant", "org_id": "org-cdt"}
    )

    ref = await s3_storage.put_object(
        org_id="org-cdt", object_key=KEY, data=b"hello", content_type="application/pdf"
    )
    assert ref.bucket == "documents"

    body = await s3_storage.get_object(org_id="org-cdt", object_key=KEY)
    assert body == b"hello"

    url = await s3_storage.presign_get(org_id="org-cdt", object_key=KEY)
    assert "documents" in url and KEY in url


async def test_presign_defaults_to_15_minute_expiry(s3_storage) -> None:
    import time
    from urllib.parse import parse_qs, urlparse

    url = await s3_storage.presign_get(org_id="org", object_key=KEY)
    params = parse_qs(urlparse(url).query)
    if "X-Amz-Expires" in params:
        assert params["X-Amz-Expires"] == ["900"]
    else:
        expiry = int(params["Expires"][0])
        assert 850 < expiry - time.time() < 950


async def test_tenant_storage_config_uses_its_own_bucket(
    s3_storage, container, storage_endpoint
) -> None:
    await container.tenancy.provision("org-cdt")
    await container.mongo.tenant_db("org-cdt")["settings"].update_one(
        {"_id": "tenant"},
        {"$set": {"storage_config": _config(storage_endpoint, "tenant-bucket").__dict__}},
    )

    ref = await s3_storage.put_object(
        org_id="org-cdt", object_key=KEY, data=b"data", content_type="application/pdf"
    )
    assert ref.bucket == "tenant-bucket"

    body = await s3_storage.get_object(org_id="org-cdt", object_key=KEY)
    assert body == b"data"


async def test_object_key_layout() -> None:
    key = object_key(
        datetime(2026, 9, 5), UUID("12345678-1234-5678-1234-567812345678"), "invoice.pdf"
    )
    assert key == "2026/09/12345678-1234-5678-1234-567812345678/invoice.pdf"


async def test_missing_bucket_raises_clear_error(storage_endpoint: str) -> None:
    class _Resolver:
        async def resolve(self, org_id: str) -> StorageConfig:
            return _config(storage_endpoint, "does-not-exist")

    storage = S3Storage(_Resolver())
    with pytest.raises(StorageError):
        await storage.put_object(org_id="org", object_key=KEY, data=b"x", content_type="text/plain")


async def test_malformed_storage_config_raises_clear_error(s3_storage, container) -> None:
    await container.mongo.tenant_db("org-cdt")["settings"].insert_one(
        {"_id": "tenant", "org_id": "org-cdt", "storage_config": {"bucket": "documents"}}
    )

    with pytest.raises(StorageError, match="org-cdt"):
        await s3_storage.put_object(
            org_id="org-cdt", object_key=KEY, data=b"x", content_type="text/plain"
        )


async def test_large_body_survives_client_close(s3_storage) -> None:
    data = os.urandom(1024 * 1024)
    key = "2026/09/12345678-1234-5678-1234-567812345678/large.bin"

    await s3_storage.put_object(
        org_id="org-cdt", object_key=key, data=data, content_type="application/octet-stream"
    )

    assert await s3_storage.get_object(org_id="org-cdt", object_key=key) == data


async def test_check_storage_config_accepts_usable_bucket(storage_endpoint: str) -> None:
    await check_storage_config(_config(storage_endpoint, "documents"))


async def test_check_storage_config_rejects_missing_bucket(storage_endpoint: str) -> None:
    with pytest.raises(StorageError, match="does-not-exist"):
        await check_storage_config(_config(storage_endpoint, "does-not-exist"))