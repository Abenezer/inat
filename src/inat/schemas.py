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


class InvoiceLineItem(BaseModel):
    description: str = Field(
        ...,
        description=(
            "Line-item description: prefer the matching Business-context Product name "
            "when the printed text clearly refers to it (fixing OCR spelling/casing); "
            "otherwise copy verbatim. Line items are not limited to the catalog."
        ),
    )
    quantity: Decimal = Field(
        ..., gt=0, description="Number of units on this line (must be greater than zero)."
    )
    unitPrice: Decimal = Field(
        ...,
        description=(
            "Price per single unit, before VAT. May be negative on discount or credit lines."
        ),
    )
    vatRate: Decimal = Field(
        ...,
        ge=0,
        le=1,
        description=(
            "VAT rate as a decimal fraction: 0.15 for 15% VAT, 0 for exempt. "
            "Must be between 0 and 1."
        ),
    )
    amount: Decimal | None = Field(
        None,
        description=(
            "The line subtotal before VAT (quantity × unit price), if printed. "
            "May be negative on discount or credit lines."
        ),
    )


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
        if f.type == DocFieldType.line_items:
            if f.required:
                fields[f.field] = (list[InvoiceLineItem], Field(...))
            else:
                fields[f.field] = (list[InvoiceLineItem], Field(default_factory=list))
            continue
        field_type = _TYPE_MAP.get(f.type)
        if field_type is None:
            raise InvalidSchemaError(f"unsupported field type {f.type!r} for {f.field!r}")
        field_kwargs: dict[str, Any] = {"description": f.description}
        if f.type == DocFieldType.string and f.pattern:
            field_kwargs["pattern"] = f.pattern
        if f.required:
            fields[f.field] = (field_type, Field(..., **field_kwargs))
        else:
            fields[f.field] = (field_type | None, Field(None, **field_kwargs))
    return create_model(  # type: ignore[call-overload]
        dt.code, __config__=ConfigDict(extra="forbid"), **fields
    )