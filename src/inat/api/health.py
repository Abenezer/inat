from typing import Annotated

from fastapi import APIRouter, Depends

from inat.deps import Container, get_container

router = APIRouter()


@router.get("/health")
async def health(container: Annotated[Container, Depends(get_container)]) -> dict[str, str]:
    try:
        mongo_ok = await container.mongo.ping()
    except Exception:
        mongo_ok = False
    return {
        "status": "ok" if mongo_ok else "error",
        "mongo": "ok" if mongo_ok else "error",
        "env": container.config.env,
    }