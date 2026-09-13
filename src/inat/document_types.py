from inat.db import Mongo
from inat.domain import DocField, DocumentType


class DocumentTypeService:
    def __init__(self, mongo: Mongo) -> None:
        self._mongo = mongo

    async def list_types(self, org_id: str) -> list[DocumentType]:
        data = await self._mongo.tenant_db(org_id)["document_types"].find({}).to_list(None)
        return [DocumentType(**item) for item in data]

    async def create_type(
        self,
        org_id: str,
        *,
        name: str,
        code: str,
        description: str = "",
        fields: list[DocField],
    ) -> DocumentType | None:
        existing = await self._mongo.tenant_db(org_id)["document_types"].find_one(
            {"code": code}
        )
        if existing is not None:
            return None
        doc_type = DocumentType(
            code=code, name=name, description=description, is_system=False, fields=fields
        )
        await self._mongo.tenant_db(org_id)["document_types"].insert_one(
            doc_type.model_dump(mode="json")
        )
        return doc_type
