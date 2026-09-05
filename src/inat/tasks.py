from typing import Annotated, Protocol
from uuid import UUID

from taskiq import AsyncBroker, TaskiqDepends

from inat.db import Mongo
from inat.extract import TextExtractor
from inat.ports import LLMClient, StorageClient
from inat.understanding import UnderstandingService


class PipelineServices(Protocol):
    mongo: Mongo
    storage: StorageClient
    llm: LLMClient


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
        ).run(document, org_id)

    broker.register_task(process_document, task_name="process_document")