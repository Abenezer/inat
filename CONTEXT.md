# Context

Terms used across the in@ document intake platform.

## Document intake
- **Document**: a file a tenant submits for intake (PDF, image, …), the unit of processing in the platform.
- **Document type**: the business classification of a document (e.g. outgoing invoice, incoming invoice, contract). Each type defines the metadata fields the system extracts and validates.
- **Document type description**: short prose on a document type saying what the type is, shown to the classifier so it can tell look-alike types apart. Distinct from *field* descriptions, which guide metadata extraction.
- **Outgoing invoice**: a sales invoice a business creates for its own customers. On approval it is delivered as an **outgoing invoice draft** to the invoicing system (efoy). Its metadata carries the customer and detailed line items.
- **Incoming invoice**: an invoice a business receives from a supplier; distinct from outgoing invoices. Its metadata carries the supplier (name + TIN), line items, an optional expense *category*, and (on fiscal receipts) the *MRC*.
- **Metadata**: the extracted, validated fields for a document of a given type.
- **Extracted text**: the raw OCR/text content pulled from a document; feeds classification, metadata, and summary. Stored but not surfaced for review or search.
- **Organization** (org): the authenticated user's tenant. Derived exclusively from the truAuth identity (a session cookie or an API key acting as its owner); never caller-supplied. All data is stored per-org.
- **Submitter**: the authenticated user who submitted a document (their name, falling back to email). Derived from identity, not caller-claimed.

## Withholding tax
- **Withholding receipt**: a receipt the party making a payment issues to the party receiving it, evidencing tax withheld at source from that payment. Its taxpayer holds a claim against the tax authority for the withheld amount.
- **Withholding agent**: the party that withholds tax from a payment it makes, and so issues the receipt. The customer on a *withholding receivable*, this business on a *withholding payable*. Distinct from the *taxpayer*, the party the receipt names as the claimant.
- **Withheld tax**: tax withheld at source from a payment, owed by the payer to the tax authority on the payee's behalf and claimable by the payee from the tax authority. The payee never receives it, so it is not a payment and not income in hand.
- **Withholding receivable**: a withholding receipt issued to this business by a customer acting as *withholding agent*, because they withheld tax from a payment they made us. It evidences a claim this business holds against the tax authority. The taxpayer is always this business, so the receipt never needs to name it; the withholding agent, being a customer, is named.
- **Withholding payable**: a withholding receipt this business issues, as *withholding agent*, to a supplier when it withholds tax from a payment to them. It evidences tax this business owes the tax authority on the supplier's behalf; the supplier is the taxpayer and so the receipt names them, and this business's own name needs no field because it heads the receipt.
- **Withholding rate**: the share of a payment withheld as tax, recorded as a decimal fraction like a VAT rate (0.03 for 3% on services, 0.30 for 30% on distributions). A single receipt may present more than one rate line but is recorded as one rate.
- **Gross base**: the amount of the payment a withholding was computed on, before the tax is withheld — not the tax withheld and not the net paid out. Distinct from *withheld tax* by that same difference.

## Business context
- **Business context**: free-text instructions per org describing the org's business (business name, customers, vendors, products, terminology, quirks), injected into every LLM call to sharpen classification, metadata extraction, and summaries. Edited by admins; distinct from *Organization*, which is the tenant identity itself.
- **Business name**: the trading name of the org's business. It is system-owned: sourced from truAuth's `orgName` and cached in the platform; admins do not set it, but the free-text business context can add names (e.g. trade names, aliases) that elaborate on it.

## Authentication
- **Credential**: a truAuth session cookie or an API key. Both resolve to the same authenticated user and their organization. All API routes authenticate through truAuth; there is no shared service key.

## Pipeline
- **Review**: the human step where a reviewer checks and corrects a document's metadata before approval.
- **Review queue**: the list of documents awaiting a reviewer's action — PendingReview (approve/correct/reject), plus DispatchFailed (needs a manual retry) and Dispatching (in flight). It is the landing surface of the review UI.
- **Review page**: the per-document surface where a reviewer sees the summary, extracted metadata, confidence, and original file, then acts: correct, change type, reject, or approve. "Confirm to dispatch" is the Approve action.
- **Approval**: the act of releasing a reviewed document for delivery to its connector(s).
- **Dispatch**: delivering an approved document to a connector (the external system that consumes it).
- **Connector**: the external system a document is delivered to. A connector is specific to one document type.
- **Connector credential**: the secret a connector uses to authenticate to its external system. Today every connector is a truwrk-ecosystem target (efoy), so a connector uses the same truAuth API key that authenticates its org — one key, one identity. For an out-of-ecosystem webhook, a connector could instead carry its own distinct credential.

## Integration with efoy (invoicing)
- **Outgoing invoice draft**: the efoy-side record an outgoing invoice is dispatched to. efoy assigns its `id` and its own `invoiceNumber`, and computes subtotal/VAT from the line items. The invoice number extracted from the document is sent as a reference; when a Draft or Issued invoice for the same customer already carries that number (compared numerically, so `000193` matches `193`), efoy attaches the original document to that invoice instead of creating a duplicate. A reference already owned by a different customer is refused (409). The extracted issue date is also sent (`referenceDate`) and efoy warns when it does not match the date the invoice is actually issued in efoy.
- **Actual withholding receipt amount** (`WithholdingReceiptAmount`): the tax actually withheld as printed on a customer-issued withholding receipt, recorded on the outgoing invoice it belongs to. It is evidence of the claim against the tax authority, not a recalculation: it never changes the invoice's expected `WithholdingAmount`, its amount due, or posted accounting. Distinct from `WithholdingAmount`, the expected amount efoy computes from the customer's withholding settings.
- **Withholding receipt attachment**: pairing a *withholding receivable* with its outgoing invoice by the Sales Invoice No. printed on the receipt. efoy matches its generated invoice number first, then the source reference, and uses the customer to disambiguate. A replay of the same source document is a no-op.
- **Customer resolution**: efoy matches a supplied customer by name (case-insensitive substring) within the connector's business, creating the customer if no match exists.
- **Branch resolution**: efoy resolves a supplied branch by name, or falls back to the business's default branch when omitted.

## Integration with efoy (expense)
- **Bill draft**: the efoy-side record created when an incoming invoice is dispatched (the purchase-side mirror of an *outgoing invoice draft*). efoy assigns its `id` and its own `billNumber`, computes totals from the line items, and creates it as a *draft* — posting it stays a human action. The extracted invoice number is stored as the vendor receipt reference; the extracted date becomes the bill date.
- **Vendor resolution**: efoy matches a supplied vendor by TIN (exact) or name (case-insensitive substring) within the connector's business, creating the vendor if no match exists — the mirror of *customer resolution*.
- **Uncategorized category**: the per-tenant fallback expense category efoy assigns to a bill draft when the document carries no category — or a supplied category name matches no active efoy category, e.g. after the *Business context* list drifts — so a required category never blocks intake; a reviewer re-categorizes later.
- **Expense category extraction**: for an incoming invoice, the AI picks exactly one category name from the "Expense categories" list in the *Business context*, preferring a specific category and falling back to the closest group's catch-all ("Other …") when nothing specific fits; it is sent to efoy as `categoryName`. efoy resolves an exact category name first, then a group name to that group's catch-all, then a substring match, else *Uncategorized*. The list is tenant-maintained and can drift from efoy's taxonomy.
- **MRC (Machine Registration Code)**: the code printed on a fiscal receipt alongside its FS invoice number; absent on manual receipts. Extracted from an incoming invoice and stored on the bill draft.
- **Intake idempotency**: the source document's identity (`sourceSystem` + `sourceDocumentId`) is stored on the bill; replaying the same document returns the existing bill instead of creating a duplicate, so dispatch retries are safe.
