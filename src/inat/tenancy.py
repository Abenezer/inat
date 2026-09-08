from datetime import UTC, datetime
from uuid import UUID

from pymongo.errors import DuplicateKeyError

from inat.db import Mongo, tenant_db_name
from inat.documents import Document, from_document_mongo, to_document_mongo
from inat.domain import SYSTEM_DOCUMENT_TYPES


class TenancyService:
    def __init__(self, mongo: Mongo) -> None:
        self._mongo = mongo
        self._tenants = self._mongo.system_db["tenants"]

    @property
    def system_db(self):
        return self._mongo.system_db

    def tenant_db(self, org_id: str):
        return self._mongo.tenant_db(org_id)

    async def ensure_schema(self) -> None:
        await self._tenants.create_index("org_id", unique=True)
        await self._mongo.system_db["users"].create_index("org_id")
        await self._mongo.system_db["connectors"].create_index("org_id")

    async def provision(self, org_id: str) -> None:
        await self.ensure_schema()
        tenant_db = self.tenant_db(org_id)
        await tenant_db["documents"].create_index(
            "idempotency_key",
            unique=True,
            partialFilterExpression={"idempotency_key": {"$type": "string"}},
        )
        try:
            await self._tenants.insert_one(
                {"org_id": org_id, "tenant_db": tenant_db_name(org_id), "created_at": _now()}
            )
        except DuplicateKeyError:
            pass
        else:
            await tenant_db["document_types"].insert_many(
                [t.model_dump(mode="json") for t in SYSTEM_DOCUMENT_TYPES]
            )
            await tenant_db["settings"].update_one(
                {"_id": "tenant"},
                {"$setOnInsert": {"org_id": org_id, "created_at": _now()}},
                upsert=True,
            )

        # Keep system document types in sync so schema changes reach already-provisioned tenants.
        for doc_type in SYSTEM_DOCUMENT_TYPES:
            await tenant_db["document_types"].update_one(
                {"code": doc_type.code, "is_system": True},
                {"$set": doc_type.model_dump(mode="json")},
                upsert=True,
            )

    async def next_document_id(self, org_id: str) -> str:
        year = datetime.now(UTC).year
        counter = self.tenant_db(org_id)["counters"]
        updated = await counter.find_one_and_update(
            {"_id": "document", "year": year},
            {"$inc": {"seq": 1}},
            upsert=True,
            return_document=True,
        )
        seq = int(updated["seq"])
        return f"DOC-{year}-{seq:06d}"

    async def create_document(self, org_id: str, doc_number: str) -> Document:
        doc = Document(org_id=org_id, doc_number=doc_number)
        await self._mongo.documents(org_id).insert_one(to_document_mongo(doc))
        return doc

    async def get_document(self, org_id: str, document_id: UUID) -> Document | None:
        data = await self._mongo.documents(org_id).find_one({"_id": str(document_id)})
        return from_document_mongo(data) if data else None


def _now() -> str:
    return datetime.now(UTC).isoformat()