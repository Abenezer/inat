from datetime import date
from decimal import Decimal
from typing import Any, cast

import pytest
from pydantic import BaseModel, ValidationError

from inat.domain import DocField, DocFieldType, DocumentType
from inat.schemas import InvalidSchemaError, compile_document_type


def _type(*fields: DocField) -> DocumentType:
    return DocumentType(code="t", name="Test", fields=list(fields))


def _field(name: str, ftype: DocFieldType, *, required: bool = False) -> DocField:
    return DocField(field=name, type=ftype, label=name, required=required)


async def test_compiles_to_pydantic_model_usable_with_instructor() -> None:
    model = cast(
        Any,
        compile_document_type(_type(_field("supplierName", DocFieldType.string, required=True))),
    )
    assert issubclass(model, BaseModel)
    assert model.__name__ == "t"


async def test_required_fields_are_enforced() -> None:
    model = cast(Any, compile_document_type(
        _type(
            _field("supplierName", DocFieldType.string, required=True),
            _field("amount", DocFieldType.currency),
        )
    ))
    with pytest.raises(ValidationError):
        model(amount=Decimal("10.00"))

    instance = model(supplierName="ABC PLC", amount=Decimal("10.00"))
    assert instance.supplierName == "ABC PLC"


async def test_unknown_fields_are_rejected() -> None:
    model = cast(Any, compile_document_type(_type(_field("name", DocFieldType.string))))
    with pytest.raises(ValidationError):
        model(name="x", extra="nope")


async def test_each_field_type_validates() -> None:
    model = cast(Any, compile_document_type(
        _type(
            _field("s", DocFieldType.string),
            _field("n", DocFieldType.number),
            _field("d", DocFieldType.date),
            _field("c", DocFieldType.currency),
            _field("e", DocFieldType.email),
        )
    ))
    instance = model(s="text", n=1.5, d="2026-09-05", c="58374.50", e="a@b.com")
    assert instance.s == "text"
    assert instance.n == 1.5
    assert instance.d == date(2026, 9, 5)
    assert instance.c == Decimal("58374.50")
    assert instance.e == "a@b.com"

    with pytest.raises(ValidationError):
        model(s="text", n=1.5, d="2026-09-05", c="58374.50", e="not-an-email")


async def test_optional_fields_default_to_none() -> None:
    model = cast(Any, compile_document_type(_type(_field("amount", DocFieldType.currency))))
    instance = model()
    assert instance.amount is None


async def test_unsupported_field_type_is_rejected() -> None:
    with pytest.raises(ValidationError):
        DocumentType(
            code="t",
            name="Test",
            fields=[DocField(field="x", type="bogus", label="x")],  # type: ignore[arg-type]
        )


async def test_missing_field_name_is_rejected() -> None:
    dt = DocumentType(
        code="t", name="Test", fields=[DocField(field="", type=DocFieldType.string, label="x")]
    )
    with pytest.raises(InvalidSchemaError):
        compile_document_type(dt)


async def test_system_invoice_type_compiles_and_accepts_typed_data() -> None:
    from inat.domain import SYSTEM_DOCUMENT_TYPES

    incoming = next(t for t in SYSTEM_DOCUMENT_TYPES if t.code == "incoming_invoice")
    model = cast(Any, compile_document_type(incoming))

    instance = model(
        supplierName="ABC PLC", invoiceNumber="INV-001", date="2026-08-20", amount="58374"
    )
    assert instance.amount == Decimal("58374")