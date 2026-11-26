from decimal import Decimal
from typing import Any, cast

import pytest
from pydantic import ValidationError

from inat.domain import SYSTEM_DOCUMENT_TYPES, DocumentType
from inat.ports import AuthContext
from inat.schemas import compile_document_type
from tests.helpers import classify_as, stored_document, submit, text_pdf

COOKIE = {"Cookie": "session=abc"}
ADMIN = AuthContext(auth_id="admin-1", org_id="org-cdt", roles=("admin",))

RECEIVABLE = "withholding_receivable"
PAYABLE = "withholding_payable"

CORE_FIELDS = ["date", "refNo", "amount", "rate", "withholdAmount"]

# Example Customer PLC withholding receipt to Example Business PLC, No 000123.
SAMPLE_RECEIVABLE = {
    "customerName": "Example Customer PLC",
    "customerTin": "1234567890",
    "invoiceNumber": None,
    "date": "2026-01-15",
    "refNo": "000123",
    "amount": "100000.00",
    "rate": 0.03,
    "withholdAmount": "3000.00",
}

# The reverse: a receipt Example Business issued. Our own TIN heads the page;
# the supplier is the taxpayer named in the box.
SAMPLE_PAYABLE = {
    "supplierName": "ACME Corp",
    "supplierTin": "0009876543",
    "invoiceNumber": "0000266",
    "date": "2026-01-15",
    "refNo": "000124",
    "amount": "120000.00",
    "rate": 0.03,
    "withholdAmount": "3600.00",
}


def _system_type(code: str) -> DocumentType:
    return next(t for t in SYSTEM_DOCUMENT_TYPES if t.code == code)


async def _as_admin(container) -> None:
    container.auth.auth = ADMIN


def _model(code: str) -> Any:
    return cast(Any, compile_document_type(_system_type(code)))


async def test_both_types_are_system_types_with_descriptions() -> None:
    for code in (RECEIVABLE, PAYABLE):
        doc_type = _system_type(code)
        assert doc_type.is_system is True
        assert doc_type.description

    assert "the government owes us" in _system_type(RECEIVABLE).description
    assert "we owe the tax authority" in _system_type(PAYABLE).description


async def test_types_listed_for_an_existing_tenant(client, container) -> None:
    await _as_admin(container)

    resp = await client.get("/v1/document-types", headers=COOKIE)

    assert resp.status_code == 200
    listed = {t["code"]: t for t in resp.json()["documentTypes"]}
    assert RECEIVABLE in listed
    assert PAYABLE in listed
    assert {f["field"] for f in listed[RECEIVABLE]["fields"]} == {
        "customerName",
        "customerTin",
        "invoiceNumber",
        *CORE_FIELDS,
    }
    assert {f["field"] for f in listed[PAYABLE]["fields"]} == {
        "supplierName",
        "supplierTin",
        "invoiceNumber",
        *CORE_FIELDS,
    }


async def test_both_types_share_one_definition_of_the_core_fields() -> None:
    """Guards ADR 0003: the rate guidance is the only 0-1 bound, so the two types
    must not be free to drift apart."""
    receivable = {f.field: f for f in _system_type(RECEIVABLE).fields}
    payable = {f.field: f for f in _system_type(PAYABLE).fields}

    for name in CORE_FIELDS:
        assert receivable[name] == payable[name], f"{name} drifted between the two types"


async def test_receivable_records_the_customer_and_not_ourselves() -> None:
    fields = {f.field: f for f in _system_type(RECEIVABLE).fields}

    assert fields["customerName"].required is True
    assert fields["customerTin"].required is False
    assert fields["customerTin"].pattern == r"^\d{10}$"
    # The taxpayer on a receivable is always us, so we record no field for it.
    assert "taxpayerName" not in fields
    assert "taxpayerTin" not in fields
    assert "supplierName" not in fields


async def test_payable_records_the_supplier_from_the_taxpayer_box() -> None:
    fields = {f.field: f for f in _system_type(PAYABLE).fields}

    assert fields["supplierName"].required is True
    assert "Taxpayer's Name" in fields["supplierName"].description
    assert "not from the letterhead" in fields["supplierName"].description
    assert fields["supplierTin"].required is False
    assert "customerName" not in fields


async def test_party_tin_guidance_names_all_three_boxes() -> None:
    """A withholding receipt prints up to three 10-digit TINs, all of which satisfy
    the field pattern, so the guidance has to say which box to read."""
    for code, field in ((RECEIVABLE, "customerTin"), (PAYABLE, "supplierTin")):
        description = {f.field: f for f in _system_type(code).fields}[field].description
        assert "letterhead" in description
        assert "Taxpayer" in description
        assert "margin" in description
        assert "never a field" in description


async def test_rate_guidance_forbids_the_printed_whole_number() -> None:
    fields = {f.field: f for f in _system_type(RECEIVABLE).fields}
    description = fields["rate"].description

    assert "0.03 for the printed 3%" in description
    assert "3% is 0.03, not 3" in description
    assert "between 0 and 1" in description


async def test_money_is_distinguished_from_gross_and_net() -> None:
    fields = {f.field: f for f in _system_type(RECEIVABLE).fields}

    assert "before any tax was withheld" in fields["amount"].description
    assert "Not the tax withheld" in fields["amount"].description
    assert "not the net amount" in fields["amount"].description
    assert "Amount × rate" in fields["withholdAmount"].description


async def test_receipt_number_is_required_and_distinct_from_the_invoice() -> None:
    fields = {f.field: f for f in _system_type(RECEIVABLE).fields}

    assert fields["refNo"].required is True
    assert "cited by in a tax claim" in fields["refNo"].description
    assert "Not the Sales Invoice No." in fields["refNo"].description
    assert fields["invoiceNumber"].required is False


async def test_types_reach_a_tenant_provisioned_before_they_existed(container) -> None:
    """Adding these types must not need a migration: a tenant that was provisioned
    before they existed picks them up on its next provision."""
    service = container.tenancy
    await service.provision("org-cdt")
    tenant = service.tenant_db("org-cdt")

    await tenant["document_types"].delete_many({"code": {"$in": [RECEIVABLE, PAYABLE]}})
    assert await tenant["document_types"].count_documents({"code": RECEIVABLE}) == 0

    await service.provision("org-cdt")

    for code in (RECEIVABLE, PAYABLE):
        stored = await tenant["document_types"].find_one({"code": code})
        assert stored is not None
        assert stored["is_system"] is True
        assert stored["description"]


async def test_compiled_schema_accepts_the_sample_receivable() -> None:
    validated = _model(RECEIVABLE).model_validate(SAMPLE_RECEIVABLE)

    assert validated.date.isoformat() == "2026-01-15"
    assert validated.refNo == "000123"
    assert validated.amount == Decimal("100000.00")
    assert validated.withholdAmount == Decimal("3000.00")
    assert validated.customerName == "Example Customer PLC"
    assert validated.invoiceNumber is None


async def test_compiled_schema_accepts_the_sample_payable() -> None:
    validated = _model(PAYABLE).model_validate(SAMPLE_PAYABLE)

    assert validated.supplierName == "ACME Corp"
    assert validated.supplierTin == "0009876543"
    assert validated.withholdAmount == Decimal("3600.00")


async def test_rate_round_trips_as_a_json_number() -> None:
    """`number` stores a float; `currency` stores a decimal string. Consumers must
    know that or they will misread the money fields."""
    dumped = _model(RECEIVABLE).model_validate(SAMPLE_RECEIVABLE).model_dump(mode="json")

    assert dumped["rate"] == 0.03
    assert isinstance(dumped["rate"], float)
    assert dumped["amount"] == "100000.00"
    assert isinstance(dumped["amount"], str)
    assert dumped["withholdAmount"] == "3000.00"


async def test_rate_coerces_from_the_string_a_reviewer_types() -> None:
    validated = _model(RECEIVABLE).model_validate({**SAMPLE_RECEIVABLE, "rate": "0.03"})

    assert validated.rate == 0.03


async def test_missing_receipt_number_is_rejected() -> None:
    """The receipt number is the one field that makes the receipt citable."""
    payload = {**SAMPLE_RECEIVABLE, "refNo": None}

    with pytest.raises(ValidationError):
        _model(RECEIVABLE).model_validate(payload)


async def test_missing_gross_base_is_rejected() -> None:
    with pytest.raises(ValidationError):
        _model(RECEIVABLE).model_validate({**SAMPLE_RECEIVABLE, "amount": None})


async def test_malformed_party_tin_is_rejected() -> None:
    with pytest.raises(ValidationError):
        _model(RECEIVABLE).model_validate({**SAMPLE_RECEIVABLE, "customerTin": "000107911"})


async def test_receivable_reaches_review_and_approves_without_a_connector(
    client, container
) -> None:
    classify_as(container, doc_type=RECEIVABLE)
    resp = await submit(
        client,
        container,
        data=text_pdf(
            "Receipt For Withholding Tax on Payments No 000123 Example Customer PLC "
            "Amount 100,000.00 3% Tax Withhold Birr 3,000.00"
        ),
        content_type="application/pdf",
        filename="withholding.pdf",
    )
    assert resp.status_code == 202
    await container.broker.wait_all()

    stored = await stored_document(container, resp)
    assert stored["status"] == "PendingReview"
    assert stored["document_type"] == RECEIVABLE
    assert set(stored["metadata"]) == {*CORE_FIELDS, "customerName", "customerTin", "invoiceNumber"}

    approved = await client.post(
        f"/v1/review/{resp.json()['documentId']}/approve", headers=COOKIE
    )
    assert approved.status_code == 200
    await container.broker.wait_all()

    stored = await stored_document(container, resp)
    assert stored["status"] == "Completed"
    assert stored["dispatch_results"] == []
    assert container.webhook.posts == []


async def test_payable_reaches_review_and_approves_without_a_connector(
    client, container
) -> None:
    classify_as(container, doc_type=PAYABLE)
    resp = await submit(
        client,
        container,
        data=text_pdf(
            "Receipt For Withholding Tax on Payments No 000124 Taxpayer ACME Corp "
            "Amount 120,000.00 3% 3,600.00"
        ),
        content_type="application/pdf",
        filename="withholding.pdf",
    )
    assert resp.status_code == 202
    await container.broker.wait_all()

    stored = await stored_document(container, resp)
    assert stored["status"] == "PendingReview"
    assert stored["document_type"] == PAYABLE
    assert set(stored["metadata"]) == {*CORE_FIELDS, "supplierName", "supplierTin", "invoiceNumber"}

    approved = await client.post(
        f"/v1/review/{resp.json()['documentId']}/approve", headers=COOKIE
    )
    assert approved.status_code == 200
    await container.broker.wait_all()

    stored = await stored_document(container, resp)
    assert stored["status"] == "Completed"
    assert stored["dispatch_results"] == []


async def test_classification_prompt_offers_both_types_with_guidance(
    client, container
) -> None:
    classify_as(container, doc_type=RECEIVABLE)
    resp = await submit(
        client,
        container,
        data=text_pdf("Receipt For Withholding Tax on Payments No 000123"),
        content_type="application/pdf",
        filename="withholding.pdf",
    )
    assert resp.status_code == 202
    await container.broker.wait_all()

    _, user = container.llm.extract_calls[0]
    assert "- withholding_receivable: Withholding Receivable —" in user
    assert "- withholding_payable: Withholding Payable —" in user
    assert "money the government owes us" in user
    assert "money we owe the tax authority" in user
