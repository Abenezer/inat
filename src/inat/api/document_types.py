from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from inat.deps import Container, get_container, require_admin
from inat.domain import DocField, DocFieldType, DocumentType, document_type_payload
from inat.ports import AuthContext
from inat.schemas import InvalidSchemaError, compile_document_type

router = APIRouter(prefix="/v1")


class DocFieldBody(BaseModel):
    field: str = Field(min_length=1)
    type: DocFieldType
    label: str = Field(min_length=1)
    description: str = ""
    hint: str = ""
    required: bool = False
    pattern: str = ""


class DocumentTypeCreate(BaseModel):
    name: str = Field(min_length=1)
    code: str = Field(min_length=1)
    description: str = Field("", max_length=1000)
    fields: list[DocFieldBody] = Field(min_length=1)


@router.get("/document-types")
async def list_document_types(
    auth: Annotated[AuthContext, Depends(require_admin)],
    container: Annotated[Container, Depends(get_container)],
) -> dict[str, list[dict[str, Any]]]:
    await container.tenancy.provision(auth.org_id)
    types = await container.document_types.list_types(auth.org_id)
    return {"documentTypes": [document_type_payload(t) for t in types]}


@router.post("/document-types", status_code=status.HTTP_201_CREATED)
async def create_document_type(
    body: DocumentTypeCreate,
    auth: Annotated[AuthContext, Depends(require_admin)],
    container: Annotated[Container, Depends(get_container)],
) -> dict[str, Any]:
    fields = [DocField(**f.model_dump()) for f in body.fields]
    try:
        compile_document_type(DocumentType(code=body.code, name=body.name, fields=fields))
    except InvalidSchemaError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await container.tenancy.provision(auth.org_id)
    doc_type = await container.document_types.create_type(
        auth.org_id, name=body.name, code=body.code, description=body.description, fields=fields
    )
    if doc_type is None:
        raise HTTPException(status_code=409, detail=f"document type {body.code!r} exists")
    return document_type_payload(doc_type)
