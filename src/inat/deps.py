from dataclasses import dataclass

from fastapi import Request

from inat.config import Settings
from inat.db import Mongo
from inat.ports import AuthContext, LLMClient, Notifier, SessionValidator, StorageClient
from inat.storage import S3Storage, SettingsStorageResolver, StorageConfig
from inat.tenancy import TenancyService


class LLMStub:
    async def complete(self, *, system: str, user: str) -> str:
        raise NotImplementedError("LLM adapter arrives with the AI understanding ticket")


class NotifierStub:
    async def send(self, **_: object) -> None:
        raise NotImplementedError("Notifier adapter arrives with the review notifications ticket")


class SessionValidatorStub:
    async def validate(self, cookie: str) -> AuthContext | None:
        raise NotImplementedError("Auth adapter arrives with the review ticket")


@dataclass
class Container:
    config: Settings
    mongo: Mongo
    tenancy: TenancyService
    llm: LLMClient
    storage: StorageClient
    notifier: Notifier
    auth: SessionValidator


def get_container(request: Request) -> Container:
    return request.app.state.container


def build_container(
    config: Settings,
    *,
    llm: LLMClient | None = None,
    storage: StorageClient | None = None,
    notifier: Notifier | None = None,
    auth: SessionValidator | None = None,
) -> Container:
    mongo = Mongo(config.mongo_uri, config.mongo_db)
    platform_storage = StorageConfig(
        bucket=config.default_storage_bucket,
        endpoint=config.minio_endpoint,
        access_key=config.minio_access_key,
        secret_key=config.minio_secret_key,
        secure=config.minio_secure,
        path_style=True,
    )
    storage = storage or S3Storage(SettingsStorageResolver(mongo, platform_storage))
    return Container(
        config=config,
        mongo=mongo,
        tenancy=TenancyService(mongo),
        llm=llm or LLMStub(),
        storage=storage,
        notifier=notifier or NotifierStub(),
        auth=auth or SessionValidatorStub(),
    )