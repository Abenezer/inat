import os
from collections.abc import AsyncGenerator, Generator

os.environ.setdefault("INAT_TASKIQ_BROKER", "memory")

import pytest
from httpx import ASGITransport, AsyncClient

from inat.config import Settings
from inat.deps import Container, build_container
from inat.main import create_app
from tests.fakes import FakeLLM, FakeNotifier, FakeSessionValidator, FakeStorage


@pytest.fixture(scope="session")
def mongo_uri() -> Generator[str, None, None]:
    try:
        from testcontainers.community.mongodb import MongoDbContainer
    except ImportError:
        pytest.skip("testcontainers not installed", allow_module_level=True)

    with MongoDbContainer("mongo:8") as mongo:
        yield mongo.get_connection_url()


@pytest.fixture
def config(mongo_uri: str) -> Settings:
    return Settings(
        env="test",
        mongo_uri=mongo_uri,
        mongo_db="inat_test",
        taskiq_broker="memory",
    )


@pytest.fixture
async def container(config: Settings) -> AsyncGenerator[Container, None]:
    c = build_container(
        config,
        llm=FakeLLM(),
        storage=FakeStorage(),
        notifier=FakeNotifier(),
        auth=FakeSessionValidator(),
    )
    await c.mongo.client.drop_database(config.mongo_db)
    yield c
    await c.mongo.close()


@pytest.fixture
async def app(container: Container):
    return create_app(config=container.config, container=container)


@pytest.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c