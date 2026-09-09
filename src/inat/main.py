from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import taskiq_fastapi
from fastapi import FastAPI

from inat import __version__
from inat.api.connectors import router as connectors_router
from inat.api.document_types import router as document_types_router
from inat.api.documents import router as documents_router
from inat.api.health import router as health_router
from inat.api.review import router as review_router
from inat.api.settings import router as settings_router
from inat.config import Settings
from inat.deps import Container, build_container


def create_app(config: Settings | None = None, container: Container | None = None) -> FastAPI:
    config = config or Settings()
    owns_container = container is None
    container = container or build_container(config)
    broker = container.broker

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await container.dispatch.recover_stale()
        yield
        if owns_container:
            await container.mongo.close()

    app = FastAPI(title="in@ Document Intake", version=__version__, lifespan=lifespan)
    app.state.container = container
    app.state.broker = broker
    app.include_router(health_router)
    app.include_router(documents_router)
    app.include_router(connectors_router)
    app.include_router(document_types_router)
    app.include_router(review_router)
    app.include_router(settings_router)
    taskiq_fastapi.init(broker, app)
    return app


app = create_app()