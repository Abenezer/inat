# A withholding receivable attaches to its invoice and records the actual amount

A customer-issued withholding receipt is dispatched to efoy and attached to the
outgoing invoice named by its **Sales Invoice No.** efoy matches that number
against its generated `InvoiceNumber` first, then against the invoice's
`ReferenceNumber` (the number printed on the source invoice when it was
imported). The customer on the receipt disambiguates a reference shared by more
than one customer and is verified against the invoice before anything is
written.

efoy records the receipt as **`WithholdingReceiptAmount`**, the actual tax
withheld as printed on the receipt, together with the receipt number and date.
It deliberately does **not** overwrite the invoice's expected
`WithholdingAmount`, its `AmountDue`, or any posted accounting. Withholding is
still recognized on payment; the receipt is evidence of the claim against the
tax authority, not a recalculation of the invoice. This lets a reviewer compare
what was expected with what the customer actually withheld without silently
changing the books.

The receipt is matched and written idempotently. efoy treats a replay of the
same `sourceSystem`/`sourceDocumentId`, or the same receipt number and amount,
as a no-op, so a dispatch retry is safe.

Status: accepted

Considered Options:
- **Replace `WithholdingAmount` with the receipt amount** — rejected: the
  receipt is a claim against the tax authority, and the invoice's expected
  withholding drives `AmountDue` and the payment intent. Overwriting it from a
  scanned document would silently change a posted document's arithmetic.
- **Create a child `WithholdingReceipt` entity per receipt** — deferred: a
  scalar amount covers the common one-receipt-per-invoice case and keeps the
  invoice read model simple. If partial payments produce multiple receipts for
  one invoice in practice, replacing the scalar with a child collection is the
  natural next step.
- **Match only efoy's `InvoiceNumber`** — rejected: invoices imported from
  another system carry the source number as `ReferenceNumber`, and the receipt
  may print that number before efoy assigns its own.

Consequences:
- `WithholdingReceiptAmount` is informational. Any future feature that wants the
  receipt amount to affect `AmountDue` or the payment intent must make that a
  deliberate accounting change, not a side effect of intake.
- The scalar is last-write-wins for a second, different receipt on the same
  invoice. The receipt number and source document id make retries idempotent,
  but do not model multiple receipts. Revisit with a child entity when that
  case appears.
- `withholding_payable` remains capture-only; only the receivable has a
  dispatch contract.
