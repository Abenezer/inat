from taskiq_redis import ListQueueBroker

from inat.config import Settings
from inat.jobs import create_broker


def test_redis_broker_disables_socket_timeout() -> None:
    broker = create_broker(
        Settings(taskiq_broker="redis", redis_url="redis://localhost:6379")
    )
    assert isinstance(broker, ListQueueBroker)
    assert broker.connection_pool.connection_kwargs["socket_timeout"] is None


async def test_app_registered_tasks_run_inline(app) -> None:
    broker = app.state.broker
    task = broker.find_task("process_document")
    assert task is not None

    await task.kiq("12345678-1234-5678-1234-567812345678", "org-cdt")
    await broker.wait_all()