# A withholding receipt is recorded as one rate, not as line items

A withholding receipt form presents **two** rate lines — 3% on services
(Income Tax Proclamation 979/2016 Art. 92/1) and 30% on distributions
(Art. 92/4) — of which a correctly completed receipt fills in exactly **one**;
two filled lines is a clerical error on the form, not a document shape we must
model. So `withholding_receivable` and `withholding_payable` each record a
single scalar `rate` and `withholdAmount` rather than reusing the `line_items`
field type the invoice types already use.

Status: accepted

Considered Options:
- `line_items`, one row per rate line — handles the two-line case exactly, but
  buys it at the cost of a nested table for a document that has one row. A
  reviewer correcting a `line_items` field edits a table to fix one number.
- Summing multiple filled rate lines into one `withholdAmount` and deriving an
  effective rate — rejected: the result appears on no line of the document and
  the rate corresponds to no printed rate, so a reviewer holding the receipt
  could never verify it. Wrong, invisibly.
- Two explicit optional pairs (`serviceRate`/`serviceWithheld`,
  `dividendRate`/`dividendWithheld`) — rejected: encodes the current statutory
  rates into the schema, so a rate change or a third rate is a schema change
  and a migration.

Consequences:
- `rate` is a decimal fraction, matching `vatRate` (`0.03` for 3%), not a
  percentage integer. It is a top-level `DocField`, and `DocField` has no
  `ge`/`le`, so the field **description** is the only thing bounding it to
  0–1. That description is load-bearing; if it drifts, `3` gets stored as `3`.
- If a two-line receipt is ever seen in the wild, the extraction takes the
  first filled line top-down (3% services) and the second is dropped. Revisit
  this ADR if that happens rather than assuming the form grew a line.
- Because `DocField` cannot express constraints, there is no way to also
  express `pattern` on a numeric field. The rate's 0–1 bound, the
  "one filled line" rule, and the `0.03 for 3%` mapping all have to live in
  prose. Budget for editing prose in `src/inat/domain.py`; note that system
  types are re-`$set` on every provision (`src/inat/tenancy.py:52-58`), so a
  hand-edit in the database is silently reverted.

## Dispatch is deliberately deferred

> **Update:** dispatch for `withholding_receivable` was added in
> `docs/adr/0004-withholding-receivable-attaches-to-invoice.md`. This section
> now applies to `withholding_payable` only.

These two types are **capture-only**. No connector is bound to them, and no
dispatch contract is added, so approving one completes the document with empty
dispatch results (`src/inat/dispatch.py:224-227`) — which is the platform
working as designed, not a stub.

The field names are therefore a **future wire contract**, and renaming one
after a downstream system has consumed it is expensive. Two things follow that
are worth knowing before that work starts:

- A withholding claim is a receivable **from the tax authority**, which is
  neither of the two things efoy models today: `efoy-invoice` (a sale) and
  `efoy-bill` (an expense). A third contract is needed; `dispatch.py:30-37`
  only knows the two.
- The claim lifecycle (submitted, assessed, settled) is a new concept, not a
  new field. The current model has only per-document `status` plus a free-form
  audit log. Designing that is separate work, deliberately not smuggled in here.
