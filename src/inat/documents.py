from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from inat.db import Mongo
from inat.ports import LLMUsage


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
    human_corrected: bool = False
    llm_usage: list[dict[str, Any]] = Field(default_factory=list)
    dispatch_results: list[dict[str, Any]] = Field(default_factory=list)
    audit: list[dict[str, Any]] = Field(default_factory=list)


def audit_entry(action: str, actor: str = "system", **detail: Any) -> dict[str, Any]:
    return {"action": action, "actor": actor, "time": datetime.now(UTC).isoformat(), **detail}


def usage_entry(usage: LLMUsage, *, step: str) -> dict[str, Any]:
    return {
        "step": step,
        "model": usage.model,
        "prompt_tokens": usage.prompt_tokens,
        "completion_tokens": usage.completion_tokens,
        "latency_ms": usage.latency_ms,
        "cost": usage.cost,
    }


async def record_usage(
    mongo: Mongo, document_id: UUID, org_id: str, usage: LLMUsage, *, step: str
) -> None:
    await mongo.documents(org_id).update_one(
        {"_id": str(document_id)}, {"$push": {"llm_usage": usage_entry(usage, step=step)}}
    )


async def push_audit(
    mongo: Mongo, document_id: UUID, org_id: str, action: str, *, actor: str = "system",
    **detail: Any,
) -> None:
    await mongo.documents(org_id).update_one(
        {"_id": str(document_id)},
        {"$push": {"audit": audit_entry(action, actor=actor, **detail)}},
    )


async def record_failure(
    mongo: Mongo, document_id: UUID, org_id: str, *, action: str, reason: str
) -> None:
    await mongo.documents(org_id).update_one(
        {"_id": str(document_id)},
        {
            "$set": {"status": DocumentStatus.failed.value},
            "$push": {"audit": audit_entry(action, reason=reason)},
        },
    )


def to_document_mongo(doc: Document) -> dict[str, Any]:
    data = doc.model_dump(mode="json")
    data["_id"] = str(doc.id)
    data.pop("id")
    return data


def from_document_mongo(data: dict[str, Any]) -> Document:
    data = dict(data)
    data["id"] = UUID(data.pop("_id"))
    return Document(**data)