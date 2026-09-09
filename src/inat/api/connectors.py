from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from inat.connectors import GENERIC_CONTRACT, connector_payload
from inat.deps import Container, get_container, require_admin
from inat.ports import AuthContext

router = APIRouter(prefix="/v1")


class ConnectorCreate(BaseModel):
    name: str = Field(min_length=1)
    url: str = Field(min_length=1)
    api_key: str = Field(default="", alias="apiKey")
    enabled: bool = True
    document_types: list[str] = Field(default_factory=list, alias="documentTypes")
    contract: str = GENERIC_CONTRACT


class ConnectorUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1)
    url: str | None = Field(default=None)
    api_key: str | None = Field(default=None, alias="apiKey")
    enabled: bool | None = None
    document_types: list[str] | None = Field(default=None, alias="documentTypes")
    contract: str | None = None


@router.get("/connectors")
async def list_connectors(
    auth: Annotated[AuthContext, Depends(require_admin)],
    container: Annotated[Container, Depends(get_container)],
) -> dict[str, list[dict[str, Any]]]:
    connectors = await container.connectors.list_connectors(auth.org_id)
    return {"connectors": [connector_payload(c) for c in connectors]}


@router.post("/connectors", status_code=status.HTTP_201_CREATED)
async def create_connector(
    body: ConnectorCreate,
    auth: Annotated[AuthContext, Depends(require_admin)],
    container: Annotated[Container, Depends(get_container)],
) -> dict[str, Any]:
    _require_http_url(body.url)
    connector = await container.connectors.create(
        auth.org_id,
        name=body.name,
        url=body.url,
        api_key=body.api_key,
        enabled=body.enabled,
        document_types=body.document_types,
        contract=body.contract,
    )
    return connector_payload(connector)


@router.put("/connectors/{connector_id}")
async def update_connector(
    connector_id: UUID,
    body: ConnectorUpdate,
    auth: Annotated[AuthContext, Depends(require_admin)],
    container: Annotated[Container, Depends(get_container)],
) -> dict[str, Any]:
    if body.url is not None:
        _require_http_url(body.url)
    connector = await container.connectors.update(
        auth.org_id,
        connector_id,
        name=body.name,
        url=body.url,
        api_key=body.api_key,
        enabled=body.enabled,
        document_types=body.document_types,
        contract=body.contract,
    )
    if connector is None:
        raise HTTPException(status_code=404, detail="connector not found")
    return connector_payload(connector)


def _require_http_url(url: str) -> None:
    if not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=422, detail="connector url must use http or https")
