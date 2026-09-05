from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from inat.deps import Container, get_container, require_admin
from inat.ports import AuthContext

router = APIRouter(prefix="/v1")


class SettingsUpdate(BaseModel):
    notification_phone: str = Field(..., alias="notificationPhone")


@router.get("/settings")
async def get_settings(
    auth: Annotated[AuthContext, Depends(require_admin)],
    container: Annotated[Container, Depends(get_container)],
) -> dict[str, str]:
    return await container.settings.get(auth.org_id)


@router.put("/settings")
async def update_settings(
    body: SettingsUpdate,
    auth: Annotated[AuthContext, Depends(require_admin)],
    container: Annotated[Container, Depends(get_container)],
) -> dict[str, str]:
    return await container.settings.update(auth.org_id, body.notification_phone)