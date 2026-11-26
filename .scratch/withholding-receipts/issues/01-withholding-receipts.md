# 01: Withholding receipts (receivable & payable)

**What to build:** Two new system document types for Ethiopian withholding-tax
receipts, so the platform can capture the evidence of tax withheld at source in
both directions.

- **`withholding_receivable`** — a customer withheld tax from a payment they
  made us. It evidences a claim **we** hold against the tax authority.
- **`withholding_payable`** — we withheld tax from a payment we made a
  supplier. It evidences tax **we** owe the tax authority on their behalf.

A user submits an Example Customer PLC withholding receipt; it classifies as
`withholding_receivable`, the date, receipt number, gross amount, rate and
withheld amount extract along with the customer, a reviewer sees and corrects
them, and approval completes the document. The same path works for a receipt we
issued to a supplier, which reads the supplier from the Taxpayer box instead of
the letterhead.

**Blocked by:** None (can start immediately). Glossary and decisions:
`../spec.md`; single-rate decision and deferred dispatch: ADR 0003.

**Status:** done

- [x] Both types are system types and reach an already-provisioned tenant with
      no migration step
- [x] Each type carries a description naming who is the taxpayer, so the
      classifier can tell a receipt issued *to* us from one we issued
- [x] Both types share one definition of the five common fields, so their
      labels and extraction guidance cannot drift apart
- [x] The withholding rate records as a decimal fraction (`0.03` for a printed
      3%), never as the printed whole number
- [x] The gross amount, the rate and the withheld amount are all required; the
      sales invoice number is optional and may be absent
- [x] The party recorded is the customer on a receivable and the supplier on a
      payable; this business's own name and TIN are recorded on neither
- [x] A receivable reads the customer TIN from the letterhead and a payable
      reads the supplier TIN from the Taxpayer box, never the tax authority's
      vertically-printed margin TIN and never our own
- [x] The gross amount is distinguished from the withheld amount, which is
      distinguished from the net paid
- [x] Approving either type with no connector bound completes the document with
      empty dispatch results
- [x] The stored metadata round-trips: rate as a JSON number, money fields as
      decimal strings
- [x] Full suite, lint and type checks pass
