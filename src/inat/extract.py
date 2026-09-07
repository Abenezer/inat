import logging
from io import BytesIO
from uuid import UUID

from pypdf import PdfReader

from inat.db import Mongo
from inat.documents import (
    Document,
    DocumentStatus,
    audit_entry,
    from_document_mongo,
    record_failure,
    record_usage,
)
from inat.ports import LLMClient, StorageClient

logger = logging.getLogger(__name__)

OCR_SYSTEM_PROMPT = (
    "Extract all text from this document image verbatim. "
    "Return only the extracted text, no commentary."
)


class TextExtractor:
    def __init__(self, *, mongo: Mongo, storage: StorageClient, llm: LLMClient) -> None:
        self._mongo = mongo
        self._storage = storage
        self._llm = llm

    async def extract(self, document_id: UUID, org_id: str) -> None:
        data = await self._mongo.documents(org_id).find_one({"_id": str(document_id)})
        if data is None:
            return
        doc = from_document_mongo(data)

        if doc.file_ref is None:
            await self._fail(doc, "no stored file to extract")
            return

        await self._set_status(doc, DocumentStatus.processing)

        if doc.extracted_text.strip():
            await self._record_text(doc, doc.extracted_text)
            return

        try:
            file_data = await self._storage.get_object(
                org_id=org_id, object_key=doc.file_ref["objectKey"]
            )
            kind, mime = _detect_kind(file_data, doc.content_type)
            text = _extract_pdf_text(file_data) if kind == "pdf" else ""
        except Exception as exc:
            await self._fail(doc, str(exc))
            return

        if text.strip():
            await self._record_text(doc, text)
            return

        try:
            result = await self._llm.ocr(
                system=OCR_SYSTEM_PROMPT,
                data=file_data,
                content_type=mime,
            )
        except Exception as exc:
            await self._fail(doc, str(exc))
            return

        if not result.text.strip():
            await self._fail(doc, "OCR produced no text")
            return

        await record_usage(self._mongo, doc.id, doc.org_id, result.usage, step="ocr")
        await self._record_text(doc, result.text)

    async def _set_status(self, doc: Document, status: DocumentStatus) -> None:
        await self._update(doc, {"$set": {"status": status.value}})

    async def _record_text(self, doc: Document, text: str) -> None:
        await self._update(
            doc,
            {
                "$set": {"extracted_text": text},
                "$push": {"audit": audit_entry("TextExtracted")},
            },
        )

    async def _fail(self, doc: Document, reason: str) -> None:
        logger.warning("text extraction failed for %s: %s", doc.id, reason)
        await record_failure(
            self._mongo, doc.id, doc.org_id, action="TextExtractionFailed", reason=reason
        )

    async def _update(self, doc: Document, update: dict) -> None:
        await self._mongo.documents(doc.org_id).update_one({"_id": str(doc.id)}, update)


_IMAGE_MAGIC: tuple[tuple[bytes, str], ...] = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"II*\x00", "image/tiff"),
    (b"MM\x00*", "image/tiff"),
)


def _detect_kind(data: bytes, content_type: str) -> tuple[str, str]:
    if data.startswith(b"%PDF-"):
        return "pdf", "application/pdf"
    for magic, mime in _IMAGE_MAGIC:
        if data.startswith(magic):
            return "image", mime
    if content_type == "application/pdf":
        return "pdf", content_type
    if content_type in ("image/jpeg", "image/png", "image/tiff"):
        return "image", content_type
    return "unknown", content_type


def _extract_pdf_text(data: bytes) -> str:
    reader = PdfReader(BytesIO(data))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(pages).strip()