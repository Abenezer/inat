from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol, TypeVar
from uuid import UUID

import aioboto3
from botocore.config import Config as BotocoreConfig
from botocore.exceptions import BotoCoreError, ClientError

from inat.db import Mongo
from inat.ports import StorageRef

_T = TypeVar("_T")


class StorageConfigResolver(Protocol):
    async def resolve(self, org_id: str) -> "StorageConfig": ...


@dataclass(frozen=True)
class StorageConfig:
    bucket: str
    endpoint: str
    access_key: str
    secret_key: str
    region: str | None = None
    secure: bool = False
    path_style: bool = True


class StorageError(Exception):
    pass


def object_key(dt: datetime, document_id: UUID, filename: str) -> str:
    return f"{dt.year:04d}/{dt.month:02d}/{document_id}/{filename}"


class SettingsStorageResolver:
    def __init__(self, mongo: Mongo, platform: StorageConfig) -> None:
        self._mongo = mongo
        self._platform = platform

    async def resolve(self, org_id: str) -> StorageConfig:
        settings = await self._mongo.tenant_db(org_id)["settings"].find_one({"_id": "tenant"})
        configured = (settings or {}).get("storage_config")
        if not configured:
            return self._platform
        try:
            return StorageConfig(**configured)
        except (TypeError, ValueError) as exc:
            raise StorageError(f"invalid storage config for tenant {org_id}: {exc}") from exc


class S3Storage:
    def __init__(self, resolver: StorageConfigResolver) -> None:
        self._resolver = resolver
        self._sessions: dict[StorageConfig, aioboto3.Session] = {}

    def _session(self, config: StorageConfig) -> aioboto3.Session:
        session = self._sessions.get(config)
        if session is None:
            session = aioboto3.Session(
                aws_access_key_id=config.access_key,
                aws_secret_access_key=config.secret_key,
                region_name=config.region,
            )
            self._sessions[config] = session
        return session

    def _client(self, config: StorageConfig):
        url = f"{'https' if config.secure else 'http'}://{config.endpoint}"
        botocore_config = BotocoreConfig(
            s3={"addressing_style": "path" if config.path_style else "virtual"}
        )
        return self._session(config).client("s3", endpoint_url=url, config=botocore_config)

    async def _execute(
        self,
        org_id: str,
        operation: str,
        call: Callable[[Any, Any], Awaitable[_T]],
    ) -> tuple[StorageConfig, _T]:
        config = await self._resolver.resolve(org_id)
        try:
            async with self._client(config) as s3:
                result = await call(config, s3)
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(f"failed to {operation} for tenant {org_id}: {exc}") from exc
        return config, result

    async def put_object(
        self, *, org_id: str, object_key: str, data: bytes, content_type: str
    ) -> StorageRef:
        config, _ = await self._execute(
            org_id,
            "store",
            lambda cfg, s3: s3.put_object(
                Bucket=cfg.bucket, Key=object_key, Body=data, ContentType=content_type
            ),
        )
        return StorageRef(bucket=config.bucket, object_key=object_key)

    async def get_object(self, *, org_id: str, object_key: str) -> bytes:
        async def _read(cfg: StorageConfig, s3: Any) -> bytes:
            response = await s3.get_object(Bucket=cfg.bucket, Key=object_key)
            return await response["Body"].read()

        _, data = await self._execute(org_id, "read", _read)
        return data

    async def presign_get(self, *, org_id: str, object_key: str, expires_seconds: int = 900) -> str:
        _, url = await self._execute(
            org_id,
            "presign",
            lambda cfg, s3: s3.generate_presigned_url(
                "get_object",
                Params={"Bucket": cfg.bucket, "Key": object_key},
                ExpiresIn=expires_seconds,
            ),
        )
        return url