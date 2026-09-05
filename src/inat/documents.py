from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class DocumentStatus(StrEnum):
    received = "Received"
    processing = "Processing"
    pending_review = "PendingReview"
    approved = "Approved"
    dispatching = "Dispatching"
    completed = "Completed"
    rejected = "Rejected"
    dispatch_failed = "DispatchFailed"
    failed = "Failed"


class Document(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    org_id: str
    doc_number: str
    status: DocumentStatus = DocumentStatus.received
    source: str = "api"
    submitted_by: str = ""
    idempotency_key: str | None = None
    content_type: str = ""
    file_ref: dict[str, str] | None = None
    extracted_text: str = ""
    document_type: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    summary: str = ""
    confidence: float | None = None
    llm_usage: list[dict[str, Any]] = Field(default_factory=list)
    audit: list[dict[str, Any]] = Field(default_factory=list)


def audit_entry(action: str, actor: str = "system", **detail: Any) -> dict[str, Any]:
    return {"action": action, "actor": actor, "time": datetime.now(UTC).isoformat(), **detail}


def to_document_mongo(doc: Document) -> dict[str, Any]:
    data = doc.model_dump(mode="json")
    data["_id"] = str(doc.id)
    data.pop("id")
    return data


def from_document_mongo(data: dict[str, Any]) -> Document:
    data = dict(data)
    data["id"] = UUID(data.pop("_id"))
    return Document(**data)