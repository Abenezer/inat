from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class DocFieldType(StrEnum):
    string = "string"
    number = "number"
    date = "date"
    currency = "currency"
    email = "email"


class DocField(BaseModel):
    field: str
    type: DocFieldType
    label: str
    description: str = ""
    required: bool = False


class DocumentType(BaseModel):
    code: str
    name: str
    is_system: bool = False
    fields: list[DocField] = Field(default_factory=list)


def document_type_payload(doc_type: DocumentType) -> dict[str, Any]:
    return {
        "code": doc_type.code,
        "name": doc_type.name,
        "isSystem": doc_type.is_system,
        "fields": [
            {
                "field": f.field,
                "type": f.type.value,
                "label": f.label,
                "description": f.description,
                "required": f.required,
            }
            for f in doc_type.fields
        ],
    }


SYSTEM_DOCUMENT_TYPES: list[DocumentType] = [
    DocumentType(
        code="incoming_invoice",
        name="Incoming Invoice",
        is_system=True,
        fields=[
            DocField(
                field="supplierName",
                type=DocFieldType.string,
                label="Supplier",
                required=True,
            ),
            DocField(
                field="invoiceNumber",
                type=DocFieldType.string,
                label="Invoice number",
                required=True,
            ),
            DocField(
                field="date",
                type=DocFieldType.date,
                label="Date",
            ),
            DocField(
                field="amount",
                type=DocFieldType.currency,
                label="Amount",
                required=True,
            ),
        ],
    ),
    DocumentType(
        code="outgoing_invoice",
        name="Outgoing Invoice",
        is_system=True,
        fields=[
            DocField(
                field="customerName",
                type=DocFieldType.string,
                label="Customer",
                required=True,
            ),
            DocField(
                field="invoiceNumber",
                type=DocFieldType.string,
                label="Invoice number",
                required=True,
            ),
            DocField(
                field="date",
                type=DocFieldType.date,
                label="Date",
            ),
            DocField(
                field="amount",
                type=DocFieldType.currency,
                label="Amount",
                required=True,
            ),
        ],
    ),
    DocumentType(
        code="contract",
        name="Contract",
        is_system=True,
        fields=[
            DocField(
                field="counterpartyName",
                type=DocFieldType.string,
                label="Counterparty",
                required=True,
            ),
            DocField(
                field="startDate",
                type=DocFieldType.date,
                label="Start date",
            ),
            DocField(
                field="endDate",
                type=DocFieldType.date,
                label="End date",
            ),
            DocField(
                field="amount",
                type=DocFieldType.currency,
                label="Amount",
            ),
        ],
    ),
    DocumentType(
        code="purchase_order",
        name="Purchase Order",
        is_system=True,
        fields=[
            DocField(
                field="supplierName",
                type=DocFieldType.string,
                label="Supplier",
                required=True,
            ),
            DocField(
                field="poNumber",
                type=DocFieldType.string,
                label="PO number",
                required=True,
            ),
            DocField(
                field="date",
                type=DocFieldType.date,
                label="Date",
            ),
            DocField(
                field="amount",
                type=DocFieldType.currency,
                label="Amount",
            ),
        ],
    ),
    DocumentType(
        code="hr_letter",
        name="HR Letter",
        is_system=True,
        fields=[
            DocField(
                field="employeeName",
                type=DocFieldType.string,
                label="Employee",
                required=True,
            ),
            DocField(
                field="letterType",
                type=DocFieldType.string,
                label="Letter type",
            ),
            DocField(
                field="date",
                type=DocFieldType.date,
                label="Date",
            ),
        ],
    ),
    DocumentType(
        code="bank_statement",
        name="Bank Statement",
        is_system=True,
        fields=[
            DocField(
                field="accountHolder",
                type=DocFieldType.string,
                label="Account holder",
                required=True,
            ),
            DocField(
                field="accountNumber",
                type=DocFieldType.string,
                label="Account number",
            ),
            DocField(
                field="periodStart",
                type=DocFieldType.date,
                label="Period start",
            ),
            DocField(
                field="periodEnd",
                type=DocFieldType.date,
                label="Period end",
            ),
        ],
    ),
    DocumentType(
        code="general_letter",
        name="General Letter",
        is_system=True,
        fields=[
            DocField(
                field="subject",
                type=DocFieldType.string,
                label="Subject",
            ),
            DocField(
                field="date",
                type=DocFieldType.date,
                label="Date",
            ),
        ],
    ),
]