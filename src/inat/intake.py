from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pymongo.errors import DuplicateKeyError
from taskiq import AsyncBroker

from inat.db import Mongo
from inat.documents import Document, audit_entry, from_document_mongo, to_document_mongo
from inat.ports import StorageClient
from inat.storage import object_key
from inat.tenancy import TenancyService

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
    {".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff"}
)
SUPPORTED_CONTENT_TYPES: frozenset[str] = frozenset(
    {"application/pdf", "image/jpeg", "image/png", "image/tiff"}
)

_IMAGE_MAGIC: tuple[tuple[bytes, str], ...] = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"II*\x00", "image/tiff"),
    (b"MM\x00*", "image/tiff"),
)


def detect_content_type(data: bytes, declared: str) -> str:
    """Sniff the real content type from magic bytes, falling back to the declared type."""
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    for magic, mime in _IMAGE_MAGIC:
        if data.startswith(magic):
            return mime
    return declared


@dataclass(frozen=True)
class IntakeResult:
    document_id: str
    doc_number: str
    status: str


class IntakeService:
    def __init__(
        self,
        *,
        mongo: Mongo,
        tenancy: TenancyService,
        storage: StorageClient,
        broker: AsyncBroker,
    ) -> None:
        self._mongo = mongo
        self._tenancy = tenancy
        self._storage = storage
        self._broker = broker

    def _documents(self, org_id: str):
        return self._mongo.documents(org_id)

    async def _replay(self, existing: dict[str, Any]) -> IntakeResult:
        doc = from_document_mongo(existing)
        return IntakeResult(
            document_id=str(doc.id),
            doc_number=doc.doc_number,
            status=doc.status.value,
        )

    async def submit(
        self,
        *,
        org_id: str,
        submitter: str,
        filename: str,
        content_type: str,
        data: bytes,
        idempotency_key: str | None,
        text: str | None,
    ) -> IntakeResult:
        await self._tenancy.provision(org_id)

        if idempotency_key:
            existing = await self._documents(org_id).find_one(
                {"idempotency_key": idempotency_key}
            )
            if existing:
                return await self._replay(existing)

        content_type = detect_content_type(data, content_type)

        doc_number = await self._tenancy.next_document_id(org_id)
        doc = Document(
            org_id=org_id,
            doc_number=doc_number,
            source="api",
            submitted_by=submitter,
            idempotency_key=idempotency_key,
            content_type=content_type,
            extracted_text=text or "",
            audit=[audit_entry("DocumentReceived")],
        )

        key = object_key(datetime.now(UTC), doc.id, Path(filename).name)
        ref = await self._storage.put_object(
            org_id=org_id,
            object_key=key,
            data=data,
            content_type=content_type,
        )
        doc.file_ref = {"bucket": ref.bucket, "objectKey": ref.object_key}
        doc.audit.append(audit_entry("FileStored"))

        try:
            await self._documents(org_id).insert_one(to_document_mongo(doc))
        except DuplicateKeyError:
            existing = await self._documents(org_id).find_one(
                {"idempotency_key": idempotency_key}
            )
            return await self._replay(existing)

        task = self._broker.find_task("process_document")
        assert task is not None, "process_document task must be registered"
        await task.kiq(str(doc.id), org_id)

        return IntakeResult(
            document_id=str(doc.id),
            doc_number=doc_number,
            status=doc.status.value,
        )
