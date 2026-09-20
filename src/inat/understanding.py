import logging
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from httpx import HTTPError
from pydantic import BaseModel, Field

from inat.db import Mongo
from inat.documents import (
    Document,
    DocumentStatus,
    from_document_mongo,
    push_audit,
    record_failure,
    record_usage,
)
from inat.domain import DocumentType
from inat.orgs import OrgCache
from inat.ports import LLMClient, Notifier
from inat.schemas import compile_document_type
from inat.settings import SettingsService

logger = logging.getLogger(__name__)

CLASSIFY_SYSTEM = (
    "You classify business documents into one of the given document types. "
    "Choose the single best match and return only the classification as JSON."
)
METADATA_SYSTEM = (
    "Extract the requested structured fields from the document text. "
    "Use only values present in the text. Return exactly the requested fields as JSON. "
    "When Business context lists known Products, match each line-item description to the "
    "closest catalog entry when the text clearly refers to it (fixing OCR spelling/casing), "
    "but keep the printed wording when nothing matches — "
    "line items are not limited to the catalog. "
    "If the document is an invoice, always search the full text for the counterparty TIN "
    "(labels like TIN, Tax ID, VAT No. or tax number, often near the customer/supplier name, "
    "header, or footer); fill it when printed, otherwise leave it null — never invent one. "
    "Business context lists known counterparties with their TINs: when the extracted TIN "
    "matches a listed counterparty, use that counterparty's exact listed name in the name "
    "field, overriding whatever was printed."
)
SUMMARY_SYSTEM = (
    "Write a concise, human-readable 2-4 sentence summary of the document "
    "for a reviewer who will decide whether to approve it."
)


def with_business_context(base: str, name: str, text: str) -> str:
    lines = []
    if name:
        lines.append(f"Business name: {name}")
    if text:
        lines.append(text)
    if not lines:
        return base
    return f"{base}\n\nBusiness context:\n" + "\n".join(lines)


def _metadata_user(doc_type: DocumentType, text: str) -> str:
    return (
        f"Document type: {doc_type.name}\n"
        f"Today's date: {date.today().isoformat()}\n"
        f"Document text:\n{text}\n\nExtract the fields."
    )


class ClassificationResponse(BaseModel):
    document_type: str
    confidence: float = Field(ge=0.0, le=1.0)


@dataclass(frozen=True)
class ClassificationResult:
    document_type: DocumentType
    confidence: float


class UnderstandingService:
    def __init__(
        self,
        *,
        mongo: Mongo,
        llm: LLMClient,
        notifier: Notifier,
        settings: SettingsService,
        review_base_url: str,
    ) -> None:
        self._mongo = mongo
        self._llm = llm
        self._notifier = notifier
        self._settings = settings
        self._orgs = OrgCache(mongo)
        self._review_base_url = review_base_url

    async def _system(self, base: str, org_id: str) -> str:
        name = await self._orgs.name(org_id)
        text = await self._settings.business_context(org_id)
        return with_business_context(base, name, text)

    async def run(self, document_id: UUID, org_id: str) -> None:
        data = await self._mongo.documents(org_id).find_one({"_id": str(document_id)})
        if data is None:
            return
        doc = from_document_mongo(data)
        if doc.status != DocumentStatus.processing:
            return

        try:
            classification = await self._classify(doc, org_id)
            metadata, missing = await self._extract_intake_metadata(
                doc, classification.document_type
            )
            summary = await self.generate_summary(doc, classification.document_type, metadata)
        except Exception as exc:
            logger.warning("understanding failed for %s: %s", doc.id, str(exc)[-500:])
            await record_failure(
                self._mongo, doc.id, doc.org_id, action="UnderstandingFailed", reason=str(exc)
            )
            return

        await self._finalize(doc, classification, metadata, summary)
        if missing:
            logger.warning("partial metadata for %s: missing %s", doc.id, missing)
            await push_audit(
                self._mongo, doc.id, doc.org_id, "MetadataPartial", missingFields=missing
            )
        await self._request_review(doc, classification, metadata, summary)

    async def _classify(self, doc: Document, org_id: str) -> ClassificationResult:
        types = await self._mongo.tenant_db(org_id)["document_types"].find({}).to_list(None)
        if not types:
            raise ValueError("tenant has no document types")
        type_list = "\n".join(_type_line(t) for t in types)
        result = await self._llm.extract(
            system=await self._system(CLASSIFY_SYSTEM, org_id),
            user=(
                f"Document text:\n{doc.extracted_text}\n\n"
                f"Choose from these types:\n{type_list}\n\nReturn the classification."
            ),
            response_model=ClassificationResponse,
        )
        await record_usage(self._mongo, doc.id, doc.org_id, result.usage, step="classification")
        await push_audit(self._mongo, doc.id, doc.org_id, "Classified")
        selected = next((t for t in types if t["code"] == result.data.document_type), None)
        if selected is None:
            raise ValueError(f"classifier returned unknown type {result.data.document_type!r}")
        return ClassificationResult(
            document_type=DocumentType(**selected), confidence=result.data.confidence
        )

    async def extract_metadata(self, doc: Document, doc_type: DocumentType) -> dict:
        model = compile_document_type(doc_type)
        result = await self._llm.extract(
            system=await self._system(METADATA_SYSTEM, doc.org_id),
            user=_metadata_user(doc_type, doc.extracted_text),
            response_model=model,
        )
        await record_usage(self._mongo, doc.id, doc.org_id, result.usage, step="metadata")
        await push_audit(self._mongo, doc.id, doc.org_id, "MetadataExtracted")
        return result.data.model_dump(mode="json")

    async def _extract_intake_metadata(
        self, doc: Document, doc_type: DocumentType
    ) -> tuple[dict, list[str]]:
        model = compile_document_type(doc_type)
        result = await self._llm.extract(
            system=await self._system(METADATA_SYSTEM, doc.org_id),
            user=_metadata_user(doc_type, doc.extracted_text),
            response_model=model,
            allow_partial=True,
        )
        await record_usage(self._mongo, doc.id, doc.org_id, result.usage, step="metadata")
        metadata = result.data.model_dump(mode="json")
        if not result.partial:
            await push_audit(self._mongo, doc.id, doc.org_id, "MetadataExtracted")
            return metadata, []
        return metadata, missing_required(doc_type, metadata)

    async def generate_summary(
        self, doc: Document, doc_type: DocumentType, metadata: dict
    ) -> str:
        result = await self._llm.complete(
            system=await self._system(SUMMARY_SYSTEM, doc.org_id),
            user=(
                f"Document type: {doc_type.name}\n"
                f"Extracted fields: {metadata}\n"
                f"Document text:\n{doc.extracted_text}\n\nWrite the summary."
            ),
        )
        await record_usage(self._mongo, doc.id, doc.org_id, result.usage, step="summary")
        await push_audit(self._mongo, doc.id, doc.org_id, "SummaryGenerated")
        return result.text

    async def _finalize(
        self, doc: Document, classification: ClassificationResult, metadata: dict, summary: str
    ) -> None:
        await self._update(
            doc,
            {
                "$set": {
                    "status": DocumentStatus.pending_review.value,
                    "document_type": classification.document_type.code,
                    "metadata": metadata,
                    "summary": summary,
                    "confidence": classification.confidence,
                }
            },
        )

    async def _update(self, doc: Document, update: dict) -> None:
        await self._mongo.documents(doc.org_id).update_one({"_id": str(doc.id)}, update)

    async def _request_review(
        self, doc: Document, classification: ClassificationResult, metadata: dict, summary: str
    ) -> None:
        await push_audit(self._mongo, doc.id, doc.org_id, "ReviewRequested")
        settings = await self._settings.get(doc.org_id)
        phone = settings["notificationPhone"]
        channels = settings["notificationChannels"]
        if not phone or not channels:
            return
        try:
            await self._notifier.send(
                org_id=doc.org_id,
                recipient=phone,
                content=_review_card(doc, classification, metadata, summary),
                action_url=f"{self._review_base_url}/review/{doc.id}",
                channels=channels,
            )
        except HTTPError as exc:
            logger.warning("review notification failed for %s: %s", doc.id, exc)


def _type_line(t: dict) -> str:
    base = f"- {t['code']}: {t['name']}"
    description = str(t.get("description") or "")
    return f"{base} — {description}" if description else base


def missing_required(doc_type: DocumentType, metadata: dict) -> list[str]:
    return [
        field.field
        for field in doc_type.fields
        if field.required and _is_blank(metadata.get(field.field))
    ]


def _is_blank(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _review_card(
    doc: Document, classification: ClassificationResult, metadata: dict, summary: str
) -> str:
    lines = [
        f"New document awaiting review: {doc.doc_number}",
        f"Type: {classification.document_type.name}",
        f"Confidence: {classification.confidence:.0%}",
    ]
    lines.extend(f"{key}: {value}" for key, value in metadata.items())
    lines.append(f"Summary: {summary}")
    return "\n".join(lines)