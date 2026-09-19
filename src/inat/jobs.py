from taskiq import AsyncBroker, InMemoryBroker
from taskiq_redis import ListQueueBroker

from inat.config import Settings


def create_broker(config: Settings) -> AsyncBroker:
    if config.taskiq_broker == "memory":
        return InMemoryBroker()
    return ListQueueBroker(url=config.redis_url, socket_timeout=None)