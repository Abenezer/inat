from io import BytesIO
from uuid import UUID

from pypdf import PdfReader

from inat.db import Mongo
from inat.documents import Document, DocumentStatus, audit_entry, from_document_mongo
from inat.ports import LLMClient, LLMUsage, StorageClient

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
            text = _extract_pdf_text(file_data) if _is_pdf(file_data, doc.content_type) else ""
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
                content_type=doc.content_type,
            )
        except Exception as exc:
            await self._fail(doc, str(exc))
            return

        if not result.text.strip():
            await self._fail(doc, "OCR produced no text")
            return

        await self._record_usage(doc, result.usage, step="ocr")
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

    async def _record_usage(self, doc: Document, usage: LLMUsage, *, step: str) -> None:
        await self._update(
            doc,
            {
                "$push": {
                    "llm_usage": {
                        "step": step,
                        "model": usage.model,
                        "prompt_tokens": usage.prompt_tokens,
                        "completion_tokens": usage.completion_tokens,
                        "latency_ms": usage.latency_ms,
                        "cost": usage.cost,
                    }
                }
            },
        )

    async def _fail(self, doc: Document, reason: str) -> None:
        await self._update(
            doc,
            {
                "$set": {"status": DocumentStatus.failed.value},
                "$push": {"audit": audit_entry("TextExtractionFailed", reason=reason)},
            },
        )

    async def _update(self, doc: Document, update: dict) -> None:
        await self._mongo.documents(doc.org_id).update_one({"_id": str(doc.id)}, update)


def _is_pdf(data: bytes, content_type: str) -> bool:
    if content_type == "application/pdf":
        return True
    return data.startswith(b"%PDF-")


def _extract_pdf_text(data: bytes) -> str:
    reader = PdfReader(BytesIO(data))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(pages).strip()