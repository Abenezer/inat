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
    hint: str = ""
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


PARTY_TIN_DESCRIPTION = (
    "The party's Tax Identification Number (TIN) on this document. A withholding "
    "receipt prints up to three different 10-digit TINs, so read the right box: the "
    "letterhead TIN is the party that issued the receipt, the 'Taxpayer's "
    "Identification No.' box is the party that claims the withheld tax, and the TIN "
    "printed vertically down the page margin is the tax authority's — never a field. "
    "It is exactly 10 digits: digits only, no letters, spaces, dashes or other "
    "characters. If the printed value contains stray characters (e.g. an 'O' or 'U' "
    "standing in for '0'), normalize them to the correct digits. Leave null when not "
    "printed — never invent one."
)

WITHHOLDING_RATE_DESCRIPTION = (
    "The share of the Amount withheld as tax, as a decimal fraction: 0.03 for the "
    "printed 3%, 0.30 for the printed 30%. Never record the printed percentage as a "
    "whole number — 3% is 0.03, not 3. A correctly completed receipt fills in exactly "
    "one of its two rate lines (3% on services, Art. 92/1; 30% on distributions, "
    "Art. 92/4); when both are filled, take the first, top-down. The value must be "
    "between 0 and 1."
)


def withholding_core_fields() -> list[DocField]:
    """The five fields a withholding receipt carries whichever way it was issued.

    Both withholding types share one definition of these, labels and guidance
    included: they describe the same document mirrored, and a reviewer comparing
    two receipts side by side should see identical help. The rate guidance in
    particular is the only thing bounding it to 0-1, since a DocField cannot
    express a numeric range.
    """
    return [
        DocField(
            field="date",
            type=DocFieldType.date,
            label="Date",
            required=True,
            description=DATE_FIELD_DESCRIPTION,
            hint="Date the receipt was issued.",
        ),
        DocField(
            field="refNo",
            type=DocFieldType.string,
            label="Receipt number",
            required=True,
            description=(
                "The receipt's own serial number exactly as printed, keeping leading "
                "zeros (e.g. '000123'). This is the number the receipt is cited by in a "
                "tax claim. Not the Sales Invoice No. (that is the invoice number field), "
                "and not a bank voucher or cheque number — those are separate fields on "
                "the form."
            ),
            hint="The receipt's own serial number.",
        ),
        DocField(
            field="amount",
            type=DocFieldType.currency,
            label="Amount",
            required=True,
            description=(
                "The gross amount the withholding was computed on: the full invoice "
                "amount before any tax was withheld (e.g. '100000.00'). Not the tax "
                "withheld (that is the withheld amount field), and not the net amount "
                "actually paid."
            ),
            hint="Payment amount before withholding tax.",
        ),
        DocField(
            field="rate",
            type=DocFieldType.number,
            label="Withholding rate",
            required=True,
            description=WITHHOLDING_RATE_DESCRIPTION,
            hint="Decimal rate: 0.03 for 3%, 0.30 for 30%.",
        ),
        DocField(
            field="withholdAmount",
            type=DocFieldType.currency,
            label="Withheld amount",
            required=True,
            description=(
                "The amount of tax withheld from the Amount, in the same currency "
                "(e.g. '3000.00'). This is the figure claimed from or paid to the tax "
                "authority. It should equal Amount × rate."
            ),
            hint="Tax withheld from the amount.",
        ),
    ]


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
                "hint": f.hint,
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
                hint="Who billed us. Matched to a known vendor where possible.",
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
                hint="Supplier's 10-digit TIN, if printed.",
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
                hint="Number printed on the invoice or receipt.",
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
                hint="Code printed at the end of a fiscal receipt.",
            ),
            DocField(
                field="date",
                type=DocFieldType.date,
                label="Date",
                description=DATE_FIELD_DESCRIPTION,
                hint="Invoice date.",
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
                hint="Total due, including VAT.",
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
                hint="Expense category for this bill.",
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
                hint="Each item purchased, with quantity, price, VAT and subtotal.",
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
                hint="Who we billed. Matched to a known customer where possible.",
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
                hint="Customer's 10-digit TIN, if printed.",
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
                hint="Number printed on our invoice.",
            ),
            DocField(
                field="date",
                type=DocFieldType.date,
                label="Date",
                description=DATE_FIELD_DESCRIPTION,
                hint="Invoice date.",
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
                hint="Total due, including VAT.",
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
                hint="Each item sold, with quantity, price, VAT and subtotal.",
            ),
        ],
    ),
    DocumentType(
        code="withholding_receivable",
        name="Withholding Receivable",
        is_system=True,
        description=(
            "A tax withholding receipt a customer issued to us: they paid one of our "
            "invoices less tax withheld at source, and gave us this receipt as our "
            "evidence of it. The withheld tax is money the government owes us, which we "
            "claim from the tax authority — not money the customer owes us. Our own name "
            "and TIN appear on it as the taxpayer and are always ours, so they are not "
            "recorded; the customer is recorded as the party that withheld."
        ),
        fields=[
            *withholding_core_fields(),
            DocField(
                field="customerName",
                type=DocFieldType.string,
                label="Customer",
                required=True,
                description=(
                    "The customer who withheld the tax and issued this receipt, taken from "
                    "their letterhead at the top of the document. The Business context lists "
                    "known customers with their TINs. If the letterhead TIN (customerTin) "
                    "matches a listed customer's TIN, use that customer's Company Name "
                    "exactly as listed — even when the printed wording differs. Otherwise "
                    "copy the printed name verbatim including spelling and case."
                ),
                hint="Customer who issued the receipt and withheld the tax.",
            ),
            DocField(
                field="customerTin",
                type=DocFieldType.string,
                label="Customer TIN",
                description=PARTY_TIN_DESCRIPTION,
                hint="The customer's 10-digit TIN from the letterhead.",
                pattern=r"^\d{10}$",
            ),
            DocField(
                field="invoiceNumber",
                type=DocFieldType.string,
                label="Sales invoice number",
                description=(
                    "The number of one of our own outgoing invoices that this withholding "
                    "was taken from, as printed in the receipt's Sales Invoice No. field. "
                    "Leave null when not printed — many receipts leave it blank. This "
                    "receipt is the evidence of the claim, so never substitute another "
                    "number for it."
                ),
                hint="Our sales invoice number this withholding relates to.",
            ),
        ],
    ),
    DocumentType(
        code="withholding_payable",
        name="Withholding Payable",
        is_system=True,
        description=(
            "A tax withholding receipt we issued to a supplier: we paid one of their "
            "invoices less tax we withheld at source, and gave them this receipt as their "
            "evidence of it. The withheld tax is money we owe the tax authority on the "
            "supplier's behalf, which they claim from the tax authority. This receipt "
            "heads with our own name, so it is not recorded; the supplier is recorded as "
            "the taxpayer named on it."
        ),
        fields=[
            *withholding_core_fields(),
            DocField(
                field="supplierName",
                type=DocFieldType.string,
                label="Supplier",
                required=True,
                description=(
                    "The supplier we withheld tax from, taken from this receipt's "
                    "'Taxpayer's Name' box — not from the letterhead, which is our own name "
                    "as the party that issued the receipt. The Business context lists known "
                    "vendors with their TINs. If the Taxpayer's Identification No. "
                    "(supplierTin) matches a listed vendor's TIN, use that vendor's Company "
                    "Name exactly as listed — even when the printed wording differs. "
                    "Otherwise copy the printed name verbatim including spelling and case."
                ),
                hint="Supplier named as the taxpayer on the receipt.",
            ),
            DocField(
                field="supplierTin",
                type=DocFieldType.string,
                label="Supplier TIN",
                description=PARTY_TIN_DESCRIPTION,
                hint="The supplier's 10-digit TIN from the Taxpayer box.",
                pattern=r"^\d{10}$",
            ),
            DocField(
                field="invoiceNumber",
                type=DocFieldType.string,
                label="Sales invoice number",
                description=(
                    "The number of the supplier's invoice we were paying when we withheld, "
                    "as printed in the receipt's Sales Invoice No. field — typically the "
                    "same number as the incoming invoice for that supplier. Leave null when "
                    "not printed."
                ),
                hint="Supplier invoice number this withholding relates to.",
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
                hint="The other party to the contract.",
            ),
            DocField(
                field="startDate",
                type=DocFieldType.date,
                label="Start date",
                description=DATE_FIELD_DESCRIPTION,
                hint="When the contract starts.",
            ),
            DocField(
                field="endDate",
                type=DocFieldType.date,
                label="End date",
                description=DATE_FIELD_DESCRIPTION,
                hint="When the contract ends.",
            ),
            DocField(
                field="amount",
                type=DocFieldType.currency,
                label="Amount",
                hint="Contract value, if stated.",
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
                hint="The supplier we are ordering from.",
            ),
            DocField(
                field="poNumber",
                type=DocFieldType.string,
                label="PO number",
                required=True,
                hint="The purchase order number.",
            ),
            DocField(
                field="date",
                type=DocFieldType.date,
                label="Date",
                description=DATE_FIELD_DESCRIPTION,
                hint="Date the order was issued.",
            ),
            DocField(
                field="amount",
                type=DocFieldType.currency,
                label="Amount",
                hint="Order total, if stated.",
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
                hint="The employee the letter is about.",
            ),
            DocField(
                field="letterType",
                type=DocFieldType.string,
                label="Letter type",
                hint="What the letter is about, e.g. offer, leave or termination.",
            ),
            DocField(
                field="date",
                type=DocFieldType.date,
                label="Date",
                description=DATE_FIELD_DESCRIPTION,
                hint="Date the letter was issued.",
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
                hint="Name on the bank account.",
            ),
            DocField(
                field="accountNumber",
                type=DocFieldType.string,
                label="Account number",
                hint="The account number.",
            ),
            DocField(
                field="periodStart",
                type=DocFieldType.date,
                label="Period start",
                description=DATE_FIELD_DESCRIPTION,
                hint="Start of the statement period.",
            ),
            DocField(
                field="periodEnd",
                type=DocFieldType.date,
                label="Period end",
                description=DATE_FIELD_DESCRIPTION,
                hint="End of the statement period.",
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
                hint="What the letter is about.",
            ),
            DocField(
                field="date",
                type=DocFieldType.date,
                label="Date",
                description=DATE_FIELD_DESCRIPTION,
                hint="Date the letter was issued.",
            ),
        ],
    ),
]