from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from inat.deps import Container, get_auth_context, get_container
from inat.documents import Document, DocumentStatus, from_document_mongo, push_audit
from inat.ports import AuthContext

router = APIRouter(prefix="/review")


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


@router.post("/{document_id}/approve")
async def approve_document(
    document_id: UUID,
    auth: Annotated[AuthContext, Depends(get_auth_context)],
    container: Annotated[Container, Depends(get_container)],
) -> dict[str, str]:
    doc = await _load(container, auth, document_id)
    _require_pending_review(doc)
    await _transition(container, auth, doc, DocumentStatus.approved, "Approved")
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


async def _load(container: Container, auth: AuthContext, document_id: UUID) -> Document:
    data = await container.mongo.documents(auth.org_id).find_one({"_id": str(document_id)})
    if data is None:
        raise HTTPException(status_code=404, detail="document not found")
    return from_document_mongo(data)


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
        "fileUrl": file_url,
    }
