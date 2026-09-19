from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile

from inat.deps import Container, get_auth_context, get_container
from inat.documents import Document, DocumentStatus, from_document_mongo
from inat.intake import SUPPORTED_CONTENT_TYPES, SUPPORTED_EXTENSIONS
from inat.ports import AuthContext

router = APIRouter(prefix="/v1")


@router.get("/documents")
async def list_documents(
    auth: Annotated[AuthContext, Depends(get_auth_context)],
    container: Annotated[Container, Depends(get_container)],
    status: Annotated[list[DocumentStatus] | None, Query()] = None,
) -> dict[str, list[dict[str, Any]]]:
    await container.tenancy.provision(auth.org_id)
    collection = container.mongo.documents(auth.org_id)
    cursor = collection.find({"status": {"$in": [s.value for s in status]}} if status else {})
    docs = [from_document_mongo(d) async for d in cursor]
    docs.sort(key=lambda d: _received_time(d))
    return {"documents": [queue_payload(d) for d in docs]}


def queue_payload(doc: Document) -> dict[str, Any]:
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
        "createdAt": _received_time(doc),
    }


def _received_time(doc: Document) -> str:
    for event in doc.audit:
        if event.get("action") == "DocumentReceived":
            return event.get("time", "")
    return ""


@router.post("/documents", status_code=202)
async def create_document(
    container: Annotated[Container, Depends(get_container)],
    auth: Annotated[AuthContext, Depends(get_auth_context)],
    file: Annotated[UploadFile | None, File()] = None,
    files: Annotated[list[UploadFile] | None, File()] = None,
    idempotency_key: Annotated[str | None, Form(alias="idempotencyKey")] = None,
    text: Annotated[str | None, Form()] = None,
) -> dict[str, Any]:
    uploads = ([file] if file is not None else []) + list(files or [])
    if not uploads:
        raise HTTPException(status_code=400, detail="at least one file is required")

    payloads: list[tuple[UploadFile, bytes]] = []
    for upload in uploads:
        if not _is_supported(upload.filename or "", upload.content_type or ""):
            raise HTTPException(
                status_code=415,
                detail="unsupported file type; use PDF, JPEG, PNG, or TIFF",
            )
        data = await upload.read(container.config.max_file_size_bytes + 1)
        if len(data) > container.config.max_file_size_bytes:
            limit_mb = container.config.max_file_size_bytes // (1024 * 1024)
            raise HTTPException(
                status_code=413, detail=f"file exceeds the {limit_mb} MB size limit"
            )
        payloads.append((upload, data))

    batch = len(payloads) > 1
    documents: list[dict[str, str]] = []
    for index, (upload, data) in enumerate(payloads):
        key = _file_key(idempotency_key, index, batch=batch)
        result = await container.intake.submit(
            org_id=auth.org_id,
            submitter=auth.name or auth.email,
            filename=upload.filename or "document",
            content_type=upload.content_type or "",
            data=data,
            idempotency_key=key,
            text=text,
        )
        documents.append(
            {
                "documentId": result.document_id,
                "docNumber": result.doc_number,
                "status": result.status,
            }
        )
    return {"documents": documents, **documents[0]}


def _file_key(idempotency_key: str | None, index: int, *, batch: bool) -> str | None:
    if idempotency_key is None:
        return None
    return f"{idempotency_key}:{index}" if batch else idempotency_key


def _is_supported(filename: str, content_type: str) -> bool:
    if content_type in SUPPORTED_CONTENT_TYPES:
        return True
    return Path(filename).suffix.lower() in SUPPORTED_EXTENSIONS
