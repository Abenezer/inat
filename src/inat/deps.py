from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request
from pydantic import BaseModel
from taskiq import AsyncBroker

from inat.catch import CatchNotifier
from inat.config import Settings
from inat.db import Mongo
from inat.intake import IntakeService
from inat.jobs import create_broker
from inat.openrouter import OpenRouterLLM
from inat.ports import (
    AuthContext,
    LLMClient,
    LLMResult,
    Notifier,
    SessionValidator,
    StorageClient,
    StructuredResult,
)
from inat.settings import SettingsService
from inat.storage import S3Storage, SettingsStorageResolver, StorageConfig
from inat.tasks import register_tasks
from inat.tenancy import TenancyService
from inat.understanding import UnderstandingService


class LLMStub:
    async def complete(self, *, system: str, user: str) -> LLMResult:
        raise NotImplementedError("OpenRouter adapter requires an API key")

    async def ocr(self, *, system: str, data: bytes, content_type: str) -> LLMResult:
        raise NotImplementedError("OpenRouter adapter requires an API key")

    async def extract[T: BaseModel](
        self, *, system: str, user: str, response_model: type[T]
    ) -> StructuredResult[T]:
        raise NotImplementedError("OpenRouter adapter requires an API key")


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
    broker: AsyncBroker
    intake: IntakeService
    settings: SettingsService
    understanding: UnderstandingService


def get_container(request: Request) -> Container:
    return request.app.state.container


async def get_auth_context(
    container: Annotated[Container, Depends(get_container)],
    cookie: Annotated[str | None, Header(alias="Cookie")] = None,
) -> AuthContext:
    if not cookie:
        raise HTTPException(status_code=401, detail="missing session cookie")
    auth = await container.auth.validate(cookie)
    if auth is None:
        raise HTTPException(status_code=401, detail="invalid session")
    return auth


def require_admin(auth: Annotated[AuthContext, Depends(get_auth_context)]) -> AuthContext:
    if not ({"owner", "admin"} & set(auth.roles)):
        raise HTTPException(status_code=403, detail="admin role required")
    return auth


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
        endpoint=config.s3_endpoint,
        access_key=config.s3_access_key,
        secret_key=config.s3_secret_key,
        secure=config.s3_secure,
        path_style=True,
    )
    storage = storage or S3Storage(SettingsStorageResolver(mongo, platform_storage))
    llm = llm or _default_llm(config)
    notifier = notifier or CatchNotifier(
        base_url=config.catch_api_url, api_key=config.catch_api_key
    )
    broker = create_broker(config)
    tenancy = TenancyService(mongo)
    settings = SettingsService(mongo=mongo)
    container = Container(
        config=config,
        mongo=mongo,
        tenancy=tenancy,
        llm=llm,
        storage=storage,
        notifier=notifier,
        auth=auth or SessionValidatorStub(),
        broker=broker,
        intake=IntakeService(
            mongo=mongo, tenancy=tenancy, storage=storage, broker=broker
        ),
        settings=settings,
        understanding=UnderstandingService(
            mongo=mongo,
            llm=llm,
            notifier=notifier,
            settings=settings,
            review_base_url=config.review_base_url,
        ),
    )
    register_tasks(broker, container)
    return container


def _default_llm(config: Settings) -> LLMClient:
    if config.openrouter_api_key:
        return OpenRouterLLM(api_key=config.openrouter_api_key, model=config.openrouter_model)
    return LLMStub()