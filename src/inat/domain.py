from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class DocFieldType(StrEnum):
    string = "string"
    number = "number"
    date = "date"
    currency = "currency"
    email = "email"
    line_items = "line_items"


class DocField(BaseModel):
    field: str
    type: DocFieldType
    label: str
    description: str = ""
    required: bool = False
    pattern: str = ""


class DocumentType(BaseModel):
    code: str
    name: str
    description: str = ""
    is_system: bool = False
    fields: list[DocField] = Field(default_factory=list)


DATE_FIELD_DESCRIPTION = (
    "A calendar date. Printed dates may use dd/mm/yyyy or dd/mm/yy, day first "
    "(e.g. '07/08/2020' is 7 August 2020). Return it as YYYY-MM-DD (e.g. '2020-08-07'), "
    "converted from whatever format is printed. When day and month are ambiguous, assume "
    "day-first. Expand a two-digit year to 20yy. If no year is printed, use the current "
    "year, or the previous year when that would put the date in the future. When the "
    "printed date is unambiguous, use it as-is even if it is far in the past."
)


def document_type_payload(doc_type: DocumentType) -> dict[str, Any]:
    return {
        "code": doc_type.code,
        "name": doc_type.name,
        "description": doc_type.description,
        "isSystem": doc_type.is_system,
        "fields": [
            {
                "field": f.field,
                "type": f.type.value,
                "label": f.label,
                "description": f.description,
                "required": f.required,
                "pattern": f.pattern,
            }
            for f in doc_type.fields
        ],
    }


SYSTEM_DOCUMENT_TYPES: list[DocumentType] = [
    DocumentType(
        code="incoming_invoice",
        name="Incoming Invoice",
        is_system=True,
        description=(
            "A supplier invoice this business received and must pay: shows "
            "goods or services we purchased and what we owe the supplier."
        ),
        fields=[
            DocField(
                field="supplierName",
                type=DocFieldType.string,
                label="Supplier",
                required=True,
                description=(
                    "The supplier's name. The Business context lists known vendors with "
                    "their TINs. If the Supplier TIN on this invoice (supplierTin) matches a "
                    "listed vendor's TIN, use that vendor's Company Name exactly as listed "
                    "— even when the printed wording differs. Otherwise copy the printed name "
                    "verbatim including spelling and case (e.g. 'Canopy Supplies')."
                ),
            ),
            DocField(
                field="supplierTin",
                type=DocFieldType.string,
                label="Supplier TIN",
                description=(
                    "The supplier's Tax Identification Number (TIN) on this invoice — "
                    "always look for it (labels like TIN, Tax ID, VAT No. or tax number, "
                    "often near the supplier name, header, or footer). It is exactly 10 digits: "
                    "digits only, no letters, spaces, dashes or other characters. If the printed "
                    "value contains stray characters (e.g. an 'O' or 'U' standing in for '0'), "
                    "normalize them to the correct digits. Leave null when not printed — "
                    "never invent one."
                ),
                pattern=r"^\d{10}$",
            ),
            DocField(
                field="invoiceNumber",
                type=DocFieldType.string,
                label="Invoice number",
                required=True,
                description=(
                    "The vendor's invoice/receipt number exactly as printed, keeping leading "
                    "zeros (e.g. '0000266'). A fiscal receipt prints an FS number (e.g. "
                    "'FS No 00160057'); a manual receipt prints a plain number (e.g. '00123'). "
                    "Copy whichever is present, verbatim."
                ),
            ),
            DocField(
                field="mrc",
                type=DocFieldType.string,
                label="MRC",
                description=(
                    "The Machine Registration Code (MRC) printed on a fiscal receipt. It may be "
                    "labelled MRC, MRC No. or machine registration code — but on a fiscal receipt "
                    "that is just the small printed slip, the code is often unlabelled, sitting at "
                    "the very end of the receipt (after the amount). It appears alongside the FS "
                    "number on fiscal receipts and is absent on manual receipts; copy it verbatim "
                    "and leave null when not printed."
                ),
            ),
            DocField(
                field="date",
                type=DocFieldType.date,
                label="Date",
                description=DATE_FIELD_DESCRIPTION,
            ),
            DocField(
                field="amount",
                type=DocFieldType.currency,
                label="Amount",
                required=True,
                description=(
                    "The total amount due on the invoice, including VAT "
                    "(e.g. '29756.25')."
                ),
            ),
            DocField(
                field="category",
                type=DocFieldType.string,
                label="Category",
                description=(
                    "The single best expense category for this bill. The Business context's "
                    "'Expense categories' list names the categories this business files bills "
                    "under; choose exactly one entry from that list, copied verbatim. Prefer a "
                    "specific category; when none matches, choose the catch-all ('Other …') "
                    "category of the closest group. Leave null only when no listed category — "
                    "specific or catch-all — fits. Never invent, translate or paraphrase a "
                    "category."
                ),
            ),
            DocField(
                field="lineItems",
                type=DocFieldType.line_items,
                label="Line items",
                description=(
                    "Every line on the invoice, in order: what was purchased (description), how "
                    "many (quantity), the unit price before VAT (unitPrice), the VAT rate as a "
                    "decimal (vatRate: 0.15 for 15% VAT, 0 for exempt) and the line subtotal "
                    "before VAT (amount). For description, prefer the matching Business-context "
                    "Product name when the printed text clearly refers to it (fixing OCR "
                    "spelling/casing); otherwise copy verbatim — line items are not limited to "
                    "the catalog. Discount or credit lines may have negative unitPrice and "
                    "amount; keep their sign. Include all lines, do not merge them."
                ),
            ),
        ],
    ),
    DocumentType(
        code="outgoing_invoice",
        name="Outgoing Invoice",
        is_system=True,
        description=(
            "A sales invoice this business issued to its own customer: shows "
            "what we sold and what the customer owes us."
        ),
        fields=[
            DocField(
                field="customerName",
                type=DocFieldType.string,
                label="Customer",
                required=True,
                description=(
                    "The customer's name. The Business context lists known customers with "
                    "their TINs. If the Customer TIN on this invoice (customerTin) matches a "
                    "listed customer's TIN, use that customer's Company Name exactly as listed "
                    "— even when the printed wording differs. Otherwise copy the printed name "
                    "verbatim including spelling and case (e.g. 'Canopy Hotel')."
                ),
            ),
            DocField(
                field="customerTin",
                type=DocFieldType.string,
                label="Customer TIN",
                description=(
                    "The customer's Tax Identification Number (TIN) on this invoice — "
                    "always look for it (labels like TIN, Tax ID, VAT No. or tax number, "
                    "often near the customer name, header, or footer). It is exactly 10 digits: "
                    "digits only, no letters, spaces, dashes or other characters. If the printed "
                    "value contains stray characters (e.g. an 'O' or 'U' standing in for '0'), "
                    "normalize them to the correct digits. Leave null when not printed — "
                    "never invent one."
                ),
                pattern=r"^\d{10}$",
            ),
            DocField(
                field="invoiceNumber",
                type=DocFieldType.string,
                label="Invoice number",
                required=True,
                description=(
                    "The invoice number exactly as printed, keeping leading zeros "
                    "(e.g. '0000266')."
                ),
            ),
            DocField(
                field="date",
                type=DocFieldType.date,
                label="Date",
                description=DATE_FIELD_DESCRIPTION,
            ),
            DocField(
                field="amount",
                type=DocFieldType.currency,
                label="Amount",
                required=True,
                description=(
                    "The total amount due on the invoice, including VAT "
                    "(e.g. '29756.25')."
                ),
            ),
            DocField(
                field="lineItems",
                type=DocFieldType.line_items,
                label="Line items",
                description=(
                    "Every line on the invoice, in order: what was sold (description), how many "
                    "(quantity), the unit price before VAT (unitPrice), the VAT rate as a decimal "
                    "(vatRate: 0.15 for 15% VAT, 0 for exempt) and the line subtotal before VAT "
                    "(amount). For description, prefer the matching Business-context Product name "
                    "when the printed text clearly refers to it (fixing OCR spelling/casing); "
                    "otherwise copy verbatim — line items are not limited to the catalog. "
                    "Discount or credit lines may have negative unitPrice and amount; keep "
                    "their sign. Include all lines, do not merge them."
                ),
            ),
        ],
    ),
    DocumentType(
        code="contract",
        name="Contract",
        is_system=True,
        description=(
            "A signed agreement between this business and a counterparty "
            "setting out obligations, dates and payment terms."
        ),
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
                description=DATE_FIELD_DESCRIPTION,
            ),
            DocField(
                field="endDate",
                type=DocFieldType.date,
                label="End date",
                description=DATE_FIELD_DESCRIPTION,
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
        description=(
            "An order document this business issued to buy goods or services "
            "from a supplier, ahead of any invoice."
        ),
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
                description=DATE_FIELD_DESCRIPTION,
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
        description=(
            "A letter from Human Resources about an employee: employment, "
            "salary, leave, promotion or termination matters."
        ),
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
                description=DATE_FIELD_DESCRIPTION,
            ),
        ],
    ),
    DocumentType(
        code="bank_statement",
        name="Bank Statement",
        is_system=True,
        description=(
            "A bank-issued statement listing an account's transactions over "
            "a period, with balances."
        ),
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
                description=DATE_FIELD_DESCRIPTION,
            ),
            DocField(
                field="periodEnd",
                type=DocFieldType.date,
                label="Period end",
                description=DATE_FIELD_DESCRIPTION,
            ),
        ],
    ),
    DocumentType(
        code="general_letter",
        name="General Letter",
        is_system=True,
        description=(
            "Any other business letter that does not fit a more specific "
            "type, addressed to or from another party."
        ),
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
                description=DATE_FIELD_DESCRIPTION,
            ),
        ],
    ),
]