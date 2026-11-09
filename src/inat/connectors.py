from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from inat.db import Mongo

GENERIC_CONTRACT = "generic"
EFOY_INVOICE_CONTRACT = "efoy-invoice"
EFOY_BILL_CONTRACT = "efoy-bill"
EFOY_WITHHOLDING_RECEIVABLE_CONTRACT = "efoy-withholding-receivable"


class Connector(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    org_id: str
    name: str
    url: str
    api_key: str = ""
    enabled: bool = True
    document_types: list[str] = Field(default_factory=list)
    contract: str = GENERIC_CONTRACT


def to_connector_mongo(connector: Connector) -> dict[str, Any]:
    data = connector.model_dump(mode="json")
    data["_id"] = str(data.pop("id"))
    return data


def from_connector_mongo(data: dict[str, Any]) -> Connector:
    data = dict(data)
    data["id"] = UUID(data.pop("_id"))
    return Connector(**data)


def _mask_api_key(api_key: str) -> str:
    if not api_key:
        return ""
    if len(api_key) <= 4:
        return "****"
    return f"****{api_key[-4:]}"


def connector_payload(connector: Connector) -> dict[str, Any]:
    return {
        "id": str(connector.id),
        "name": connector.name,
        "url": connector.url,
        "apiKey": _mask_api_key(connector.api_key),
        "enabled": connector.enabled,
        "documentTypes": connector.document_types,
        "contract": connector.contract,
    }


class ConnectorService:
    def __init__(self, mongo: Mongo) -> None:
        self._mongo = mongo

    async def create(
        self,
        org_id: str,
        *,
        name: str,
        url: str,
        api_key: str,
        enabled: bool,
        document_types: list[str],
        contract: str = GENERIC_CONTRACT,
    ) -> Connector:
        connector = Connector(
            org_id=org_id,
            name=name,
            url=url,
            api_key=api_key,
            enabled=enabled,
            document_types=document_types,
            contract=contract,
        )
        await self._mongo.tenant_db(org_id)["connectors"].insert_one(
            to_connector_mongo(connector)
        )
        return connector

    async def list_connectors(self, org_id: str) -> list[Connector]:
        data = await self._mongo.tenant_db(org_id)["connectors"].find({}).to_list(None)
        return [from_connector_mongo(item) for item in data]

    async def update(
        self, org_id: str, connector_id: UUID, **fields: Any
    ) -> Connector | None:
        updates = {key: value for key, value in fields.items() if value is not None}
        if not updates:
            return await self.get(org_id, connector_id)
        result = await self._mongo.tenant_db(org_id)["connectors"].update_one(
            {"_id": str(connector_id)}, {"$set": updates}
        )
        if result.matched_count == 0:
            return None
        return await self.get(org_id, connector_id)

    async def get(self, org_id: str, connector_id: UUID) -> Connector | None:
        data = await self._mongo.tenant_db(org_id)["connectors"].find_one(
            {"_id": str(connector_id)}
        )
        return from_connector_mongo(data) if data else None

    async def matching(self, org_id: str, document_type: str | None) -> list[Connector]:
        if not document_type:
            return []
        data = (
            await self._mongo.tenant_db(org_id)["connectors"]
            .find({"enabled": True, "document_types": document_type})
            .to_list(None)
        )
        return [from_connector_mongo(item) for item in data]
