# Spec: Incoming invoice → efoy expense (bill intake)

**Status**: done (both sides implemented)
**Depends on**: efoy expense-side accepting endpoint (`POST /api/bills/intake`) — shipped

## Objective

Make an approved `incoming_invoice` document dispatch to efoy's **expense**
service as a **draft bill**, the purchase-side mirror of the existing
`outgoing_invoice` → efoy invoicing (`efoy-invoice` contract) flow.

The work is split across two repos. This spec owns the **in@ side**; the efoy
accepting endpoint is the blocking edge and is specified in
`../Efoy` (see "Accepting endpoint contract" below).

## Design tree (settled)

| # | Decision | Answer |
| - | -------- | ------ |
| 1 | Scope order | efoy accepting endpoint first, then in@ dispatch |
| 2 | efoy route | `POST /api/bills/intake` (`RestBillsController`) |
| 3 | Vendor resolution | id → TIN exact (active) → name substring (active) → auto-create |
| 4 | Category default | tenant-wide lazy "Uncategorized" group + fallback leaf |
| 5 | Line items | map when supplied, else one line from `amount` |
| 6 | Field mapping | `invoiceNumber → VendorReceiptRef`, `date → BillDate` |
| 7 | `fileUrl` | best-effort import as "Original" attachment |
| 8 | Status | `Draft` (human posts) |
| 9 | Idempotency | `SourceSystem + SourceDocumentId` on `Bill`; replay returns existing |
| 10 | Category mechanics | `EnsureSeededAsync` then find-or-create "Uncategorized" |
| 11 | Intake DTO | mirror `CreateDraftInvoiceRequest`; no category auto-create by name |
| 12 | Idempotency schema | unique `(BusinessId, SourceSystem, SourceDocumentId)`; replay = 200 |
| 13 | Line defaults | nullable `vatRate` → tenant default; `quantity` 1; `itemType` Service |
| 14 | Conventions | `RestBillsController` + resolver + service + ported SSRF/attachment |
| 15 | Numbering | intake drafts consume `BILL-nnnn` like human create |
| 16 | Contract name | `efoy-bill` (parallel to `efoy-invoice`) |
| 17 | Category extraction | in@ optional `category` field; AI picks one name from the Business context "Expense categories" list |
| 18 | Category matching | efoy exact category → group name to its catch-all → substring → "Uncategorized" |
| 19 | MRC | in@ optional `mrc` field (fiscal receipts only); mapped to efoy `mrc` on the bill |

## Accepting endpoint contract (efoy side)

`POST /api/bills/intake`, authenticated by the connector's truAuth API key,
returns `201` with a `BillDto` (or `200` with the existing bill on idempotent
replay).

Request body (camelCase JSON):

```json
{
  "sourceDocumentId": "<in@ document id>",
  "sourceSystem": "inat",
  "vendorId": null,
  "vendorName": "Supplier PLC",
  "vendorTin": "0001234567",
  "categoryId": null,
  "categoryName": null,
  "projectId": null,
  "billDate": "2026-07-09",
  "dueDate": null,
  "vendorReceiptRef": "0000266",
  "mrc": "0012345",
  "currency": null,
  "exchangeRate": null,
  "notes": null,
  "totalAmount": 29756.25,
  "fileUrl": "https://…/document.pdf",
  "lineItems": [
    { "description": "…", "quantity": 1, "unitPrice": 100.0, "vatRate": 0.15, "itemType": 0 }
  ]
}
```

Semantics:

- `vendorId` wins; else `vendorTin` exact (active); else `vendorName`
  case-insensitive substring (active); else a vendor is created.
- `categoryId` wins; else `categoryName` resolves on an exact case-insensitive
  match first, then a case-insensitive substring match; when neither matches (or
  no category is supplied) the tenant "Uncategorized" category is used.
- Empty `lineItems` → one **tax-excluded** line `unitPrice = totalAmount`
  (the document total is VAT-inclusive, so `vatRate: 0` keeps the bill gross
  equal to the printed total; a reviewer splits net/VAT later).
- `fileUrl` imported best-effort; failures never fail the request.
- Bill is created as `Draft`; no accounting/Money events are published.

## in@ work (this repo)

1. **Connector contract**: add `EFOY_BILL_CONTRACT = "efoy-bill"` to
   `src/inat/connectors.py` and a mapping branch in
   `src/inat/dispatch.py:_payload_for_contract` that emits the request body
   above from the document metadata.
2. **Document type schema**: add `supplierTin` (10-digit pattern, optional) and
   `lineItems` (same shape as `outgoing_invoice`) to the `incoming_invoice`
   system document type in `src/inat/domain.py`. Keep `amount` as the total.
3. **Connector UI**: allow selecting the `efoy-bill` contract (contracts are
   already a free string field; verify the settings UI exposes it).
4. **Tests**: mirror `tests/test_dispatch.py` coverage — payload shape for the
   `efoy-bill` contract, line-item passthrough, single-line fallback when no
   lines, and `sourceDocumentId` = document id.
5. **Category**: add an optional `category` field to `incoming_invoice`; the AI
   picks exactly one name from the Business context's "Expense categories" list
   (null when nothing fits). `_efoy_bill_payload` maps
   `metadata.category → categoryName`.
6. **MRC**: add an optional `mrc` field to `incoming_invoice` (the Machine
   Registration Code on fiscal receipts; absent on manual receipts).
   `_efoy_bill_payload` maps `metadata.mrc → mrc`.

## Out of scope

- Posting the bill in efoy (remains a human action).
- Currency inference beyond the vendor preference default (ETB).
- Non-ETB exchange-rate sourcing.
