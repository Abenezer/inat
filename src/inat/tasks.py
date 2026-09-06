from typing import Annotated, Protocol
from uuid import UUID

from taskiq import AsyncBroker, TaskiqDepends

from inat.config import Settings
from inat.db import Mongo
from inat.dispatch import DispatchService
from inat.extract import TextExtractor
from inat.ports import LLMClient, Notifier, StorageClient
from inat.settings import SettingsService
from inat.understanding import UnderstandingService


class PipelineServices(Protocol):
    config: Settings
    mongo: Mongo
    storage: StorageClient
    llm: LLMClient
    notifier: Notifier
    settings: SettingsService
    dispatch: DispatchService


def register_tasks(broker: AsyncBroker, container: PipelineServices) -> None:
    async def get_services() -> PipelineServices:
        return container

    async def process_document(
        document_id: str,
        org_id: str,
        services: Annotated[PipelineServices, TaskiqDepends(get_services)],
    ) -> None:
        document = UUID(document_id)
        await TextExtractor(
            mongo=services.mongo,
            storage=services.storage,
            llm=services.llm,
        ).extract(document, org_id)
        await UnderstandingService(
            mongo=services.mongo,
            llm=services.llm,
            notifier=services.notifier,
            settings=services.settings,
            review_base_url=services.config.review_base_url,
        ).run(document, org_id)

    broker.register_task(process_document, task_name="process_document")

    async def dispatch_document(
        document_id: str,
        org_id: str,
        services: Annotated[PipelineServices, TaskiqDepends(get_services)],
    ) -> None:
        await services.dispatch.run(UUID(document_id), org_id)

    broker.register_task(dispatch_document, task_name="dispatch_document")