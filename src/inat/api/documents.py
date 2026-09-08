from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from inat.deps import Container, get_auth_context, get_container
from inat.intake import SUPPORTED_CONTENT_TYPES, SUPPORTED_EXTENSIONS
from inat.ports import AuthContext

router = APIRouter(prefix="/v1")


@router.post("/documents", status_code=202)
async def create_document(
    container: Annotated[Container, Depends(get_container)],
    auth: Annotated[AuthContext, Depends(get_auth_context)],
    file: Annotated[UploadFile, File()],
    idempotency_key: Annotated[str | None, Form(alias="idempotencyKey")] = None,
    text: Annotated[str | None, Form()] = None,
) -> dict[str, str]:
    if not _is_supported(file.filename or "", file.content_type or ""):
        raise HTTPException(
            status_code=415, detail="unsupported file type; use PDF, JPEG, PNG, or TIFF"
        )

    data = await file.read(container.config.max_file_size_bytes + 1)
    if len(data) > container.config.max_file_size_bytes:
        limit_mb = container.config.max_file_size_bytes // (1024 * 1024)
        raise HTTPException(status_code=413, detail=f"file exceeds the {limit_mb} MB size limit")

    result = await container.intake.submit(
        org_id=auth.org_id,
        submitter=auth.name or auth.email,
        filename=file.filename or "document",
        content_type=file.content_type or "",
        data=data,
        idempotency_key=idempotency_key,
        text=text,
    )
    return {
        "documentId": result.document_id,
        "docNumber": result.doc_number,
        "status": result.status,
    }


def _is_supported(filename: str, content_type: str) -> bool:
    if content_type in SUPPORTED_CONTENT_TYPES:
        return True
    return Path(filename).suffix.lower() in SUPPORTED_EXTENSIONS