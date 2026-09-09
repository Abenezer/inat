from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ValidationError

from inat.deps import Container, get_auth_context, get_container
from inat.documents import (
    Document,
    DocumentStatus,
    audit_entry,
    from_document_mongo,
    push_audit,
)
from inat.domain import DocumentType
from inat.ports import AuthContext
from inat.schemas import compile_document_type
from inat.understanding import missing_required

router = APIRouter(prefix="/v1/review")


class CorrectBody(BaseModel):
    fields: dict[str, Any]
    summary: str | None = None


class ChangeTypeBody(BaseModel):
    document_type: str = Field(..., alias="documentType")


@router.get("/{document_id}")
async def get_review(
    document_id: UUID,
    auth: Annotated[AuthContext, Depends(get_auth_context)],
    container: Annotated[Container, Depends(get_container)],
) -> dict[str, Any]:
    doc = await _load(container, auth, document_id)
    file_url = None
    if doc.file_ref:
        file_url = await container.storage.presign_get(
            org_id=auth.org_id, object_key=doc.file_ref["objectKey"]
        )
    return _payload(doc, file_url)


@router.get("/{document_id}/audit")
async def get_audit_trail(
    document_id: UUID,
    auth: Annotated[AuthContext, Depends(get_auth_context)],
    container: Annotated[Container, Depends(get_container)],
) -> dict[str, Any]:
    doc = await _load(container, auth, document_id)
    trail = sorted(doc.audit, key=lambda event: event.get("time", ""))
    return {"documentId": str(doc.id), "audit": trail}


@router.post("/{document_id}/approve")
async def approve_document(
    document_id: UUID,
    auth: Annotated[AuthContext, Depends(get_auth_context)],
    container: Annotated[Container, Depends(get_container)],
) -> dict[str, str]:
    doc = await _load(container, auth, document_id)
    _require_pending_review(doc)
    doc_type = await _load_type(container, auth, doc.document_type)
    missing = missing_required(doc_type, doc.metadata)
    if missing:
        raise HTTPException(
            status_code=409,
            detail=f"metadata is incomplete, missing required fields: {', '.join(missing)}",
        )
    await _transition(container, auth, doc, DocumentStatus.approved, "Approved")
    await container.dispatch.submit(doc.id, auth.org_id)
    return {"documentId": str(doc.id), "status": DocumentStatus.approved.value}


@router.post("/{document_id}/reject")
async def reject_document(
    document_id: UUID,
    auth: Annotated[AuthContext, Depends(get_auth_context)],
    container: Annotated[Container, Depends(get_container)],
) -> dict[str, str]:
    doc = await _load(container, auth, document_id)
    _require_pending_review(doc)
    await _transition(container, auth, doc, DocumentStatus.rejected, "Rejected")
    return {"documentId": str(doc.id), "status": DocumentStatus.rejected.value}


@router.post("/{document_id}/retry-dispatch")
async def retry_dispatch(
    document_id: UUID,
    auth: Annotated[AuthContext, Depends(get_auth_context)],
    container: Annotated[Container, Depends(get_container)],
) -> dict[str, str]:
    doc = await _load(container, auth, document_id)
    if doc.status != DocumentStatus.dispatch_failed:
        raise HTTPException(status_code=409, detail="only a failed dispatch can be retried")
    result = await container.mongo.documents(auth.org_id).update_one(
        {"_id": str(doc.id), "status": DocumentStatus.dispatch_failed.value},
        {"$set": {"status": DocumentStatus.dispatching.value}},
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=409, detail="dispatch was already retried")
    await container.dispatch.submit(doc.id, auth.org_id)
    return {"documentId": str(doc.id), "status": DocumentStatus.dispatching.value}


async def _load(container: Container, auth: AuthContext, document_id: UUID) -> Document:
    data = await container.mongo.documents(auth.org_id).find_one({"_id": str(document_id)})
    if data is None:
        raise HTTPException(status_code=404, detail="document not found")
    return from_document_mongo(data)


async def _load_type(container: Container, auth: AuthContext, code: str | None) -> DocumentType:
    if not code:
        raise HTTPException(status_code=409, detail="document has no type")
    data = await container.mongo.tenant_db(auth.org_id)["document_types"].find_one({"code": code})
    if data is None:
        raise HTTPException(status_code=409, detail=f"unknown document type {code!r}")
    return DocumentType(**data)


@router.post("/{document_id}/correct")
async def correct_document(
    document_id: UUID,
    body: CorrectBody,
    auth: Annotated[AuthContext, Depends(get_auth_context)],
    container: Annotated[Container, Depends(get_container)],
) -> dict[str, Any]:
    doc = await _load(container, auth, document_id)
    if doc.status not in (DocumentStatus.pending_review, DocumentStatus.dispatch_failed):
        raise HTTPException(
            status_code=409,
            detail="corrections are only allowed for pending review or failed dispatch documents",
        )
    doc_type = await _load_type(container, auth, doc.document_type)
    merged = {**doc.metadata, **body.fields}
    try:
        metadata = compile_document_type(doc_type).model_validate(merged).model_dump(mode="json")
    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=exc.errors(include_url=False, include_context=False),
        ) from exc
    changes = [
        {"field": key, "before": doc.metadata.get(key), "after": value}
        for key, value in metadata.items()
        if doc.metadata.get(key) != value
    ]
    changes = [
        {"field": key, "before": doc.metadata.get(key), "after": value}
        for key, value in metadata.items()
        if doc.metadata.get(key) != value
    ]
    if body.summary is None:
        summary = await container.understanding.generate_summary(doc, doc_type, metadata)
    else:
        summary = body.summary.strip()
    if summary != doc.summary:
        changes.append({"field": "summary", "before": doc.summary, "after": summary})
    await container.mongo.documents(auth.org_id).update_one(
        {"_id": str(doc.id)},
        {
            "$set": {
                "metadata": metadata,
                "summary": summary,
                "human_corrected": True,
            },
            "$push": {
                "audit": audit_entry("CorrectionsApplied", actor=auth.auth_id, changes=changes)
            },
        },
    )
    return {
        "documentId": str(doc.id),
        "status": doc.status.value,
        "humanCorrected": True,
    }


@router.post("/{document_id}/change-type")
async def change_document_type(
    document_id: UUID,
    body: ChangeTypeBody,
    auth: Annotated[AuthContext, Depends(get_auth_context)],
    container: Annotated[Container, Depends(get_container)],
) -> dict[str, str]:
    doc = await _load(container, auth, document_id)
    _require_pending_review(doc)
    data = await container.mongo.tenant_db(auth.org_id)["document_types"].find_one(
        {"code": body.document_type}
    )
    if data is None:
        raise HTTPException(status_code=404, detail=f"unknown document type {body.document_type!r}")
    new_type = DocumentType(**data)
    metadata = await container.understanding.extract_metadata(doc, new_type)
    summary = await container.understanding.generate_summary(doc, new_type, metadata)
    await container.mongo.documents(auth.org_id).update_one(
        {"_id": str(doc.id)},
        {
            "$set": {
                "document_type": new_type.code,
                "metadata": metadata,
                "summary": summary,
                "human_corrected": False,
            },
            "$push": {
                "audit": audit_entry(
                    "TypeChanged",
                    actor=auth.auth_id,
                    from_type=doc.document_type,
                    to_type=new_type.code,
                )
            },
        },
    )
    return {
        "documentId": str(doc.id),
        "status": doc.status.value,
        "documentType": new_type.code,
    }


def _require_pending_review(doc: Document) -> None:
    if doc.status != DocumentStatus.pending_review:
        raise HTTPException(status_code=409, detail="document is not pending review")


async def _transition(
    container: Container,
    auth: AuthContext,
    doc: Document,
    status: DocumentStatus,
    action: str,
) -> None:
    await container.mongo.documents(auth.org_id).update_one(
        {"_id": str(doc.id)}, {"$set": {"status": status.value}}
    )
    await push_audit(container.mongo, doc.id, auth.org_id, action, actor=auth.auth_id)


def _payload(doc: Document, file_url: str | None) -> dict[str, Any]:
    return {
        "documentId": str(doc.id),
        "docNumber": doc.doc_number,
        "status": doc.status.value,
        "documentType": doc.document_type,
        "metadata": doc.metadata,
        "summary": doc.summary,
        "confidence": doc.confidence,
        "submittedBy": doc.submitted_by,
        "contentType": doc.content_type,
        "fileUrl": file_url,
    }
