Status: ready-for-agent

# in@ — AI-Powered Document Intake Platform (V1)

## Problem Statement

Businesses in the Truwrk ecosystem receive documents every day — incoming and outgoing invoices, contracts, purchase orders, HR letters, bank statements — through email and messaging channels. Today those documents sit in inboxes and must be manually re-keyed into the business systems (ERP, HR, procurement, CRM). There is no automated pipeline that receives a document, understands it, lets a human verify the understanding, and forwards it to the correct business system with a full audit trail.

## Solution

in@ is an AI-powered Document Intake Platform, a separate SaaS module in the Truwrk ecosystem. A tenant (a truAuth organization) submits a document to a REST intake endpoint; the platform stores the original file, extracts its text (text layer or OCR), classifies the document type, extracts structured metadata against a per-type schema, and generates a human-readable summary using Gemini Flash via OpenRouter. A reviewer verifies the result on a web review page (authenticated through truAuth's session cookie): approve, correct fields, change the type, or reject. On approval the document dispatches to the tenant's configured webhook targets, authenticated with truAuth API keys, with retries and backoff. Every step is recorded in an audit trail, and notifications flow through the catch messaging service to the tenant's notificationPhone (a catchId).

The V1 intake surface is a REST endpoint (email and Telegram collection are deferred to V2), but the processing, review, dispatch, and audit pipeline is the full product.

## User Stories

### Intake

1. As a tenant, I want to submit a document via a REST endpoint with an orgId and a submitter phone number, so that it enters the intake pipeline.
2. As a submitter, I want my submission to return a document ID and status immediately, so that I know the document was accepted and can track it.
3. As a tenant, I want to re-submit a document with the same idempotency key without creating a duplicate, so that retries over unreliable networks are safe.
4. As a tenant, I want to optionally supply pre-extracted text, so that OCR can be skipped for digital documents.
5. As a tenant, I want only PDF, JPEG, PNG, and TIFF files up to a size cap accepted, so that the pipeline never processes files it cannot handle.

### Processing pipeline

6. As a tenant, I want the original file stored immutably in my configured storage, so that I keep an authentic copy of the source.
7. As a tenant, I want text extracted from the document (from its text layer when present, otherwise via OCR), so that the platform can understand it.
8. As a tenant, I want the document classified into one of my document types, so that the right schema is applied to it.
9. As a tenant, I want structured metadata extracted against the chosen type's schema, so that downstream systems receive clean, typed data.
10. As a tenant, I want a human-readable summary generated, so that I can quickly understand what the document is without reading it.
11. As a tenant, I want per-step LLM usage (model, tokens, cost, latency) recorded on the document, so that I can understand the AI cost of processing.
12. As a tenant, I want a processed document to reach PendingReview, so that a human verifies it before anything is dispatched.

### Review

13. As a reviewer, I want to be notified via the catch messaging service when a document needs review, with a link to the review page, so that I act on it promptly.
14. As a reviewer, I want to see the summary, extracted metadata, confidence, and the original document, so that I can verify the understanding.
15. As a reviewer, I want to approve a document, so that it moves to dispatch.
16. As a reviewer, I want to correct extracted fields through a form, so that wrong data is fixed before dispatch.
17. As a reviewer, I want corrections to be schema-validated and the summary regenerated, so that downstream data stays consistent.
18. As a reviewer, I want to change a document's type and have metadata re-extracted against the new schema, so that a misclassified document is corrected without resubmission.
19. As a reviewer, I want to reject a document, so that irrelevant or unwanted documents are stopped permanently.
20. As a reviewer, I want any member of my organization to review a document, so that review is not blocked on a single person.
21. As a reviewer, I want the option to re-enter dispatch manually after a failed dispatch, so that I control recovery.

### Dispatch

22. As a tenant admin, I want to configure webhook connectors per document type, so that documents reach the correct business systems.
23. As a tenant, I want an approved document to dispatch to every enabled connector that handles its type, so that fan-out is automatic.
24. As a tenant, I want the dispatch payload to include the document ID, type, metadata, summary, extracted text, submitter, orgId, and a short-lived file URL, so that the receiving system has everything it needs.
25. As a tenant, I want dispatch retried with exponential backoff, so that transient target failures recover automatically.
26. As a tenant, I want a dispatch that exhausts its retries to be marked DispatchFailed rather than silently re-queued, so that failures are visible and controlled.
27. As a tenant, I want to be notified of dispatch success and dispatch failure, so that I know the outcome.

### Audit

28. As a tenant, I want every significant action on a document recorded in an audit trail (received, stored, text extracted, classified, metadata extracted, summary generated, review requested, approved, rejected, type changed, corrections applied, dispatch started/succeeded/failed), so that I have complete traceability.
29. As an auditor, I want the reviewer's identity recorded on review actions, so that approval history is attributable.

### Admin and configuration

30. As a tenant admin, I want to manage document types — the seven built-in system types plus my own custom types with field-list schemas — so that the platform matches the documents my business actually handles.
31. As a tenant admin, I want to manage webhook connectors (URL, truAuth API key, enabled, document types), so that dispatch goes where I configure it.
32. As a platform operator, I want per-tenant storage configuration (own S3-compatible endpoint, bucket, credentials), so that tenants can use their own storage instead of the platform's.
33. As a platform operator, I want each tenant to have a notificationPhone catchId that receives all document messages, so that notifications have a stable destination.

### Tenancy and identity

34. As a platform operator, I want tenant databases provisioned lazily on first sight of an orgId, seeded with system document types and settings, so that onboarding needs no manual database work.
35. As a user, I want to authenticate through truAuth, so that I do not maintain separate credentials for this module.
36. As a tenant, I want my data isolated in its own database, so that no other tenant can see or affect it.

### V1 surface

37. As a tenant admin, I want a review page, a connectors page, and a document types page (truAuth-protected), so that I can run the platform without any other tooling.
38. As a submitter, I want to submit a document from any HTTP client with a truAuth API key or session cookie, so that integrations can post documents programmatically.

## Implementation Decisions

### Architecture

- **Stack**: FastAPI (async Python); Taskiq + Redis for background jobs; MongoDB (PyMongo async); MinIO/S3 for files; OpenRouter (Gemini Flash) for all LLM work; Instructor + Pydantic v2 for structured extraction.
- **Deployment**: Docker Compose on the Truwrk infra, served at `in.truwrk.lo` (dev) / `in.truwrk.com` (prod) behind the Caddy reverse proxy.

### Tenancy

- **Database-per-tenant**. A **system database** holds `tenants`, `users`, and `connectors`. Each tenant gets a **tenant database** (`tenant_{orgId}`) holding `documents`, `document_types`, `audit_events`, `settings`, and `counters`.
- **Lazy provisioning**: the first time the platform sees an `orgId` (first intake or first admin session), it creates the tenant database and seeds the seven system document types and a `settings` record. No pre-provisioning pass over truAuth orgs.
- A tenant's identity is the truAuth organization ID (`orgId`). Users are synced from truAuth via sync-on-validate keyed by `authId`.

### Authentication and authorization

- **Web (review + admin)**: truAuth session cookie. Every request is validated by forwarding the cookie to truAuth `get-session`; on success the user is synced into the system database. Any member of the org can review documents; `owner`/`admin` roles can edit connectors and document types.
- **Intake**: truAuth authentication. `POST /v1/documents` accepts a truAuth session cookie or an API key (`X-Api-Key`); the organization and submitter are derived from the authenticated user's identity. No shared service key.
- **Dispatch**: each connector holds a truAuth API key (created in the truAuth dashboard, stored server-side); the receiving target verifies it via truAuth `api-key/verify`.

### Storage

- Each tenant has a `storageConfig` in its settings: `{ bucket, endpoint?, accessKey, secretKey, region?, pathStyle? }`. Buckets are **created and configured manually per tenant** (by the platform operator) — there is no auto-provisioning of buckets, and a tenant may point this at its own S3-compatible storage.
- When a tenant has no storage config yet, operations fall back to a platform-default MinIO (endpoint + bucket from environment).
- Storage config is **operator-editable only** in V1 (secret-bearing infrastructure config); tenant visibility is deferred.
- Object keys are provider-agnostic: `{yyyy}/{mm}/{uuid}/{original-filename}`. `fileRef` on a document is `{ bucket, objectKey }`; endpoint and credentials are resolved from the tenant's storage config at operation time.
- The dispatch `fileUrl` is a presigned URL (15-minute expiry) minted from the tenant's own storage config. If a tenant's storage endpoint is unreachable from target systems, pulling the file is the tenant's responsibility.

### Document model

- Primary key is an opaque UUID. A human-readable, per-tenant sequential ID is generated from the `counters` collection: `DOC-YYYY-NNNNNN`.
- A document record carries: status, document type, `fileRef`, extracted text, structured metadata, summary, confidence, submitter (`submittedBy` phone/catchId), source, per-step `llmUsage` entries, `dispatchResults`, a `correctionLog` (field, from, to, actor, time), and timestamps.

### Document types and schemas

- A document type is a field-list model, not full JSON Schema:

```
document_type = {
  name, code, isSystem,
  schema: [ { field, type: string|number|date|currency|email, label, description, required } ]
}
```

- The runtime builds a Pydantic model from the schema; Instructor extracts against it.
- Seven system types are seeded per tenant: incoming invoice, outgoing invoice, contract, purchase order, HR letter, bank statement, general letter. Custom types are created by admins in the document-types page.

### Intake (V1)

- `POST /v1/documents` — multipart: `file`, optional `idempotencyKey`, optional pre-supplied `text`. Authenticated via a truAuth session cookie or `X-Api-Key`; org and submitter derived from identity. Accepts PDF, JPEG, PNG, TIFF up to ~25 MB.
- Responds `202 { documentId, status: "Received" }` immediately; processing runs asynchronously via Taskiq.

### Processing pipeline

A single Taskiq job walks the stages, recording an audit event and `llmUsage` at each step:

1. **Store** the original file in the tenant's storage.
2. **Extract text**: read the PDF text layer when present; otherwise OCR via Gemini on OpenRouter.
3. **Classify** the document type. V1 classification input is the extracted text only (no subject/body yet); candidates are the tenant's document types.
4. **Extract metadata** via Instructor against the classified type's generated Pydantic schema.
5. **Generate summary** (human-readable).
6. Set status `PendingReview` and send the review notification through catch.

### Review

- Review happens on a web page at `in.truwrk.lo/review/{docId}`, authenticated by the truAuth cookie. Any org member may act.
- Actions: **approve**, **correct** (form editing the structured fields), **change type** (manual pick from the tenant's types, then re-extract metadata against the new schema), **reject**, **retry dispatch**.
- Corrections pass schema validation, mark the document `human_corrected`, regenerate the summary, and are audited (before/after, actor, time).
- A natural-language correction box is a documented V2 feature; V1 review is the form.

### Notifications (catch)

- All document notifications go to the tenant's `notificationPhone` (a catchId, e.g. a phone number or a catch-resolvable id like `+TENANT-branch`), via catch `POST /messages` with the service API key.
- `ReviewRequested`: the review card (type, fields, confidence, summary) plus a "Review" action button linking to the review page.
- `DispatchSucceeded` and `DispatchFailed` are also sent to the notificationPhone.

### Dispatch

- On approval, a Taskiq dispatch job runs. It fans out to **every enabled connector** whose `documentTypes` include the document's type.
- Payload: `{ documentId, documentType, metadata, summary, extractedText, submittedBy, orgId, fileUrl }`, authenticated with the connector's truAuth API key.
- Retry: 5 attempts with exponential backoff. On success the document becomes `Completed`; on exhausted retries it becomes `DispatchFailed` (terminal), the failure is audited, the notificationPhone is notified, and the review page offers a manual **Retry dispatch** action.

### Status machine (from the confirmed design)

```
Received → Processing → PendingReview → Approved → Dispatching → Completed
                                   ↘ Rejected (terminal; file kept)
                 Approved → DispatchFailed (terminal; Retry → Dispatching)
```

### Audit events

`DocumentReceived, FileStored, TextExtracted, Classified, MetadataExtracted, SummaryGenerated, ReviewRequested, CorrectionsApplied, Approved, Rejected, TypeChanged, DispatchStarted, DispatchSucceeded, DispatchFailed`.

### Deferred to V2 (documented, not built)

Email intake (per-tenant IMAP configuration), Telegram bot intake and Telegram mini-app review, natural-language corrections as the primary review UX, RAG/embeddings/semantic features, review SLA/escalation, tenant-visible storage configuration.

## Testing Decisions

- **One seam**: the public HTTP API. Tests drive the FastAPI app through `TestClient` (httpx) exactly like a client, and Taskiq jobs execute **inline** (in-memory broker / synchronous worker) so the full intake → pipeline → review → dispatch path runs inside a single test.
- **External dependencies are faked at their boundaries via dependency injection**: OpenRouter (canned OCR/classify/extract/summarize responses, including a failure case), MinIO/S3 (in-memory client that records objects and serves presigned URLs), catch (records `POST /messages` payloads), truAuth (fake session validator and API-key verifier), and webhook targets (local stub endpoints capturing payloads).
- **Real MongoDB** runs in a test container — tenant-database isolation and the atomic per-tenant document counter are the parts that must not be faked.
- **What makes a good test**: asserts external behavior only — HTTP status codes and response bodies, document status transitions, audit events, and the recorded side-effect payloads (the stored object, the catch message, the webhook POST). Tests never assert on internal implementation details.
- **Modules under test**: intake (including idempotency and validation), the processing pipeline (per stage and overall failure handling), tenant provisioning, document-type schema → Pydantic generation, review actions (approve/correct/change-type/reject/retry), dispatch (fan-out, retry, failure), notifications, audit trail, and per-tenant storage resolution.
- **Prior art**: none — this is a greenfield repo; the patterns established here become the prior art for future work.

## Out of Scope

- Email intake (per-tenant IMAP polling/forwarding) — V2.
- Telegram bot intake and Telegram review (mini-app) — V2.
- Natural-language correction as the primary review UX — V2.
- RAG, embeddings, semantic search, document Q&A, duplicate detection — future.
- Complex workflow engine, review SLA/escalation, full document-browsing dashboard.
- Tenant self-service storage configuration — V2.
- Any ingestion beyond the REST endpoint in V1.

## Further Notes

- The tenant's webhook targets, admin pages, and the ERP modules are part of the wider Truwrk ecosystem (truauth, catch, ERP); integration contracts for truauth session validation, truAuth API-key verification, and catch messaging are documented in their respective repos (`truauth/docs/integration.md`, `truauth/docs/api-keys.md`, `catch/docs/api.md`).
- LLM cost tracking is a first-class concern: per-step `llmUsage` on every document means the pilot answers the cost question without re-deriving it.
- Deviating from the confirmed design tree in this spec should be raised as an explicit decision rather than silently changed.