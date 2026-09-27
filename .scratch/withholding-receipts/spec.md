# Spec: Withholding receipts (receivable & payable)

**Status**: implemented (capture-only; dispatch deferred per ADR 0003)
**Glossary**: `CONTEXT.md` § Withholding tax
**ADR**: `docs/adr/0003-single-withholding-rate.md` (single rate, not line items; dispatch deferred)
**Sample document**: Example Customer PLC withholding receipt to Example Business PLC, `No 000123`, dated 15/01/2026, 100,000.00 gross, 3%, 3,000.00 withheld

## Objective

Add two system document types for Ethiopian withholding-tax receipts, so the
platform can capture the evidence of tax withheld at source in both directions:

- **`withholding_receivable`** — a customer withheld tax from a payment they
  made us. It evidences a claim **we** hold against the tax authority.
- **`withholding_payable`** — we withheld tax from a payment we made a
  supplier. It evidences tax **we** owe the tax authority on their behalf.

Both are named from **our** books, matching the existing `incoming_invoice` /
`outgoing_invoice` convention. Capture-only: no connector, no dispatch contract
(ADR 0003).

The name deliberately replaces the earlier `withhold_incoming` /
`withhold_outgoing`. "Incoming" already means *money we owe a supplier*
(`incoming_invoice`), so reusing it for *money the government owes us* put two
opposite meanings in one word, in adjacent codes in the classifier prompt.
"Receivable" / "payable" name the tax balance instead of a direction of payment.

## Design tree (settled)

| # | Decision | Answer |
| - | -------- | ------ |
| 1 | Type codes | `withholding_receivable`, `withholding_payable` |
| 2 | Naming axis | the tax balance in **our** books, not direction of payment |
| 3 | Build both now | yes — `withholding_payable` is a document we produced, scanned back in |
| 4 | Party recorded on receivable | `customerName` + `customerTin` (the withholding agent, from the letterhead) |
| 5 | Party recorded on payable | `supplierName` + `supplierTin` (the taxpayer, from the Taxpayer box) |
| 6 | Our own name/TIN | never recorded — constant on receivable, in our own letterhead on payable |
| 7 | `rate` representation | decimal fraction, `number` type — consistent with `vatRate` |
| 8 | `rate` when both lines filled | first filled line, top-down; two filled lines is a clerical error (ADR 0003) |
| 9 | `amount` | gross base only; no derived net field |
| 10 | `refNo` | the receipt's own serial; **required**; read-only, never generated |
| 11 | `invoiceNumber` | optional on both; links the receipt to the invoice it was taken from |
| 12 | Shared field prose | one helper for the 5 common fields, so the two types cannot drift |
| 13 | System vs tenant type | system types (`is_system=True`) — reach existing tenants with no migration |
| 14 | Dispatch | deferred; capture-only for now (ADR 0003) |

## Fields

### Shared core (5 fields, one helper)

The user's original list. Identical prose in both types — a reviewer comparing
two receipts side by side must see the same labels and the same guidance.

| field | type | label | required |
| ----- | ---- | ----- | -------- |
| `date` | `date` | Date | yes † |
| `refNo` | `string` | Receipt number | yes |
| `amount` | `currency` | Amount | yes |
| `rate` | `number` | Withholding rate | yes |
| `withholdAmount` | `currency` | Withheld amount | yes |

† **Deviation:** every other type leaves `date` optional
(`domain.py:126-131`, `:196-201`, …). Making it required here is deliberate —
a tax claim is time-barred, so the date is material, and a claim record with no
date cannot be aged or filed. Flagging it because the inconsistency will be
visible in review.

Descriptions to write:

- **`refNo`** — "The receipt's own serial number exactly as printed, keeping
  leading zeros (e.g. '000123'). This is the number the receipt is cited by in
  a tax claim. Not the Sales Invoice No. (that is `invoiceNumber`), and not a
  bank voucher or cheque number — those are separate fields on the form."
- **`amount`** — "The gross amount the withholding was computed on: the full
  invoice amount before any tax was withheld (e.g. '100000.00'). Not the tax
  withheld (that is `withholdAmount`), and not the net amount actually paid."
- **`rate`** — **load-bearing.** "The share of the amount withheld as tax, as a
  decimal fraction: 0.03 for the printed 3%, 0.30 for the printed 30%. Never
  record the printed percentage as a whole number — 3% is 0.03, not 3. A
  correctly completed receipt fills in exactly one of its two rate lines (3%
  services, Art. 92/1; 30% distributions, Art. 92/4); when both are filled,
  take the first, top-down. The value must be between 0 and 1."
- **`withholdAmount`** — "The amount of tax withheld from the amount, in the
  same currency (e.g. '3000.00'). This is the figure claimed from or paid to
  the tax authority. It should equal `amount` × `rate`."
- **`date`** — reuse `DATE_FIELD_DESCRIPTION` (`domain.py:33-40`).

### `withholding_receivable` only

| field | type | label | required |
| ----- | ---- | ----- | -------- |
| `customerName` | `string` | Customer | yes |
| `customerTin` | `string` | Customer TIN | no |
| `invoiceNumber` | `string` | Sales invoice number | no |

- **`customerName`** — the withholding agent, from the **letterhead** at the top
  of the document. Reuse the `customerName` pattern at `domain.py:184-192`:
  if the letterhead TIN matches a listed customer in the Business context, use
  that customer's Company Name exactly as listed; otherwise copy verbatim.
- **`customerTin`** — the **letterhead** TIN (sample: Example Customer PLC's
  `1234567890`). See the three-TIN hazard below.
- **`invoiceNumber`** — "The number of one of our own outgoing invoices that
  this withholding was taken from, as printed in the receipt's Sales Invoice No.
  field. Leave null when not printed — many receipts leave it blank. This
  receipt is the evidence of the claim, so never substitute another number for
  it."

### `withholding_payable` only

| field | type | label | required |
| ----- | ---- | ----- | -------- |
| `supplierName` | `string` | Supplier | yes |
| `supplierTin` | `string` | Supplier TIN | no |
| `invoiceNumber` | `string` | Sales invoice number | no |

- **`supplierName`** — the **taxpayer**, from the receipt's "Taxpayer's Name"
  box. Reuse the `supplierName` pattern at `domain.py:74-85`: match against a
  listed vendor by TIN and prefer the listed Company Name, else verbatim.
- **`supplierTin`** — the **Taxpayer's Identification No.** box (we fill this
  in). See the three-TIN hazard.
- **`invoiceNumber`** — "The number of the supplier's invoice we were paying
  when we withheld, as printed in the receipt's Sales Invoice No. field —
  typically the same number as the `incoming_invoice` for that supplier. Leave
  null when not printed."

### ⚠ The three-TIN hazard

The sample document carries **three** distinct 10-digit TINs, and telling them
apart is the single most likely extraction failure on these forms:

| Where | Sample value | Whose |
| ----- | ------------ | ----- |
| Letterhead, top-left (`TIN No.`) | `1234567890` | the withholding agent |
| `Taxpayer's Identification No.` box | `2345678901` (handwritten) | the taxpayer |
| Vertical left margin (`የግብር ታክስ ቁጥር`) | `3456789012` | the **tax authority** — never a field |

On a **receivable** the party we want is the letterhead TIN, and the Taxpayer
box holds our own constant TIN. On a **payable** our own letterhead TIN heads
the page and the party we want is in the Taxpayer box. The margin TIN is noise
in both. Each TIN description must say which box to read and that the tax
authority's is not a field. All three satisfy `^\d{10}$`, so `pattern` will not
catch a mix-up.

## Type descriptions (load-bearing for the classifier)

The classifier sees only `- code: name — description`
(`understanding.py:236-239`), so these carry the entire incoming/outgoing
discrimination.

**`withholding_receivable`** — "A tax withholding receipt a customer issued to
us: they paid one of our invoices less tax withheld at source and gave us this
receipt as our evidence of it. The withheld tax is money the government owes us,
which we claim from the tax authority — not money the customer owes us. Our own
name and TIN appear on it as the taxpayer and are always ours, so they are not
recorded; the customer is recorded as the party that withheld."

**`withholding_payable`** — "A tax withholding receipt we issued to a supplier:
we paid one of their invoices less tax we withheld at source and gave them this
receipt as their evidence of it. The withheld tax is money we owe the tax
authority on the supplier's behalf, which they claim from the tax authority.
This receipt heads with our own name, so it is not recorded; the supplier is
recorded as the taxpayer named on it."

The discriminator to keep sharp: **who is named as the taxpayer** — us on a
receivable, the supplier on a payable.

## in@ work (this repo)

1. **Shared field helper** in `src/inat/domain.py`: a module-level function
   returning the 5 core `DocField`s. The two types spread it and append their
   own three. One source of truth for the `rate` prose — the whole 0–1 bound
   lives there because `DocField` has no `ge`/`le` (`domain.py:16-22`), so a
   drifted copy would be a silent data-quality bug. Precedent:
   `DATE_FIELD_DESCRIPTION` at `domain.py:33-40`.
2. **Two `DocumentType` entries** in `SYSTEM_DOCUMENT_TYPES`
   (`domain.py:63-405`), `is_system=True`, with the descriptions above. Add
   them after `outgoing_invoice` so the invoice/withholding pairing reads in
   order in the prompt.
3. **No connector, no contract branch.** `dispatch.py:30-37` is untouched; a
   type with no matching connector approves straight to `Completed` with
   `dispatch_results == []` (`dispatch.py:224-227`, locked by
   `tests/test_dispatch.py:341-348`). This is the platform working as designed,
   not a stub.
4. **No seeding migration needed.** `tenancy.py:52-58` re-`$set`s every system
   type on each `provision()`, so both types reach existing tenants on their
   next `GET /v1/documents`, `POST /v1/documents`, or admin
   `GET/POST /v1/document-types`.

### Storage asymmetry to expect

`rate` is `number` → `float` → stored in Mongo as a JSON number `0.03`.
`amount` / `withholdAmount` are `currency` → `Decimal` → stored as a **string**
`"100000.00"` (`schemas.py:13`; asserted `tests/test_understanding.py:39`).
That asymmetry is the existing pattern, not a bug — but any consumer reading
these fields must parse `withholdAmount` as a string.

### Tests to fix

Hardcoded system-type counts, 7 → 9:

- `tests/test_tenancy.py:9` — `assert types == 7`
- `tests/test_tenancy.py:22` — `assert await …count_documents({}) == 7`
- `tests/test_document_types.py:52` — `assert len(types) == 7`
- `tests/test_document_types.py:89` — `assert len(…["documentTypes"]) == 8` → 10

`tests/test_document_types.py:200-208` (`test_system_types_carry_descriptions`)
still passes but only checks the key exists. Add real assertions in the existing
style — `assert "the government owes us" in types["withholding_receivable"]
["description"]` — so a future edit cannot empty them.

`tests/test_understanding.py:114-126` asserts a substring of the
`outgoing_invoice` prompt line, not an exhaustive list, so it survives.

### Tests to add

- `compile_document_type` for both types validates a full metadata dict, and
  rejects a missing `refNo` (the one field that makes the receipt citable).
- A `withholding_receivable` extraction over the sample's values →
  `rate == 0.03` (float, **not** `3`), `withholdAmount == "3000.00"`,
  `amount == "100000.00"`, `customerTin == "1234567890"`,
  `invoiceNumber is None` (Sales Invoice No. is blank on the sample).
- `withholding_payable` metadata with a `supplierTin` that is *not* the
  letterhead TIN, pinning the Taxpayer-box rule.
- Approving a `withholding_receivable` with no connector reaches `Completed`
  with `dispatch_results == []`.

## Out of scope

- **Dispatch.** No connector, no contract. The names `withholding_receivable` /
  `withholding_payable` and the field names above are a **future wire
  contract**; renaming after a downstream system consumes them is expensive.
- **The claim lifecycle** (submitted / assessed / settled). A new concept, not a
  new field — the current model has only per-document `status` plus a free-form
  audit log.
- **A tax-receivable contract in efoy.** A withholding claim is a receivable
  *from the tax authority*, which is neither `efoy-invoice` (a sale) nor
  `efoy-bill` (an expense). Needs a third contract.
- **`Type of Transaction`** (the form's own field, blank on the sample). The
  recorded `rate` already implies it: 0.03 is a service, 0.30 a distribution.
- **Multiple rates on one receipt.** See ADR 0003.
- **`netAmount`.** Derived (`amount − withholdAmount`), printed nowhere, and
  therefore a field that could only ever be empty.
