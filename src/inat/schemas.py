from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, create_model

from inat.domain import DocFieldType, DocumentType

_TYPE_MAP: dict[DocFieldType, type] = {
    DocFieldType.string: str,
    DocFieldType.number: float,
    DocFieldType.date: date,
    DocFieldType.currency: Decimal,
    DocFieldType.email: EmailStr,
}


class InvalidSchemaError(ValueError):
    pass


def compile_document_type(dt: DocumentType) -> type[BaseModel]:
    fields: dict[str, tuple[Any, Any]] = {}
    seen: set[str] = set()
    for f in dt.fields:
        if not f.field:
            raise InvalidSchemaError(f"document type {dt.code!r} has a field without a name")
        if f.field in seen:
            raise InvalidSchemaError(f"duplicate field {f.field!r} in {dt.code!r}")
        seen.add(f.field)
        field_type = _TYPE_MAP.get(f.type)
        if field_type is None:
            raise InvalidSchemaError(f"unsupported field type {f.type!r} for {f.field!r}")
        if f.required:
            fields[f.field] = (field_type, Field(..., description=f.description))
        else:
            fields[f.field] = (field_type | None, Field(None, description=f.description))
    return create_model(  # type: ignore[call-overload]
        dt.code, __config__=ConfigDict(extra="forbid"), **fields
    )