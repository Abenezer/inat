from taskiq import AsyncBroker, InMemoryBroker
from taskiq_redis import ListQueueBroker

from inat.config import Settings
from inat.tasks import register_tasks

broker: AsyncBroker = InMemoryBroker()


def create_broker(config: Settings) -> AsyncBroker:
    if config.taskiq_broker == "memory":
        return InMemoryBroker()
    return ListQueueBroker(url=config.redis_url)


def configure_broker(config: Settings) -> AsyncBroker:
    global broker
    broker = create_broker(config)
    register_tasks(broker)
    return broker