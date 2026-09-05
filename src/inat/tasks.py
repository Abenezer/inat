from taskiq import AsyncBroker


async def process_document(document_id: str, org_id: str) -> None:
    return None


def register_tasks(broker: AsyncBroker) -> None:
    broker.register_task(process_document, task_name="process_document")