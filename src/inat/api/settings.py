from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from inat.deps import Container, get_container, require_admin
from inat.ports import AuthContext
from inat.settings import (
    BUSINESS_CONTEXT_MAX_LENGTH,
    NOTIFICATION_CHANNELS,
    SettingsError,
    StorageUpdate,
)
from inat.storage import StorageConfig

router = APIRouter(prefix="/v1")


class StorageConfigUpdate(BaseModel):
    bucket: str = ""
    endpoint: str = ""
    access_key: str = Field(default="", alias="accessKey")
    secret_key: str = Field(default="", alias="secretKey")
    region: str | None = None
    secure: bool = False
    path_style: bool = Field(default=True, alias="pathStyle")


class StorageSettingsUpdate(BaseModel):
    enabled: bool = False
    config: StorageConfigUpdate | None = None


class SettingsUpdate(BaseModel):
    notification_phone: str = Field(..., alias="notificationPhone")
    notification_channels: list[str] | None = Field(None, alias="notificationChannels")
    business_context: str | None = Field(
        None, alias="businessContext", max_length=BUSINESS_CONTEXT_MAX_LENGTH
    )
    storage: StorageSettingsUpdate | None = None

    @field_validator("notification_channels")
    @classmethod
    def _known_channels(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        unknown = [c for c in value if c not in NOTIFICATION_CHANNELS]
        if unknown:
            raise ValueError(f"unknown notification channel(s): {', '.join(unknown)}")
        return value


@router.get("/settings")
async def get_settings(
    auth: Annotated[AuthContext, Depends(require_admin)],
    container: Annotated[Container, Depends(get_container)],
) -> dict[str, Any]:
    return await container.settings.get(auth.org_id)


@router.put("/settings")
async def update_settings(
    body: SettingsUpdate,
    auth: Annotated[AuthContext, Depends(require_admin)],
    container: Annotated[Container, Depends(get_container)],
) -> dict[str, Any]:
    storage = None
    if body.storage is not None:
        config = None
        if body.storage.config is not None:
            raw = body.storage.config
            config = StorageConfig(
                bucket=raw.bucket,
                endpoint=raw.endpoint,
                access_key=raw.access_key,
                secret_key=raw.secret_key,
                region=raw.region,
                secure=raw.secure,
                path_style=raw.path_style,
            )
        storage = StorageUpdate(enabled=body.storage.enabled, config=config)
    try:
        return await container.settings.update(
            auth.org_id,
            body.notification_phone,
            body.business_context,
            storage,
            body.notification_channels,
        )
    except SettingsError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
