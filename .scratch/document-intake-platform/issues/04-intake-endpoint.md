# 04: Intake endpoint

**What to build:** The V1 submission surface. `POST /v1/documents` accepts a multipart upload (file, orgId, submitter phoneNumber, optional idempotencyKey and pre-supplied text), authenticated by a shared service key. Valid files (PDF/JPEG/PNG/TIFF up to ~25 MB) become Received documents with the original file stored via the storage layer; the endpoint returns 202 with the document ID and status and enqueues the processing job. Re-submissions with the same idempotency key are no-ops. DocumentReceived and FileStored audit events are recorded.

**Blocked by:** 02 (tenancy foundation), 03 (storage layer).

**Status:** ready-for-agent

- [ ] A valid submission returns 202 with a document ID and status Received
- [ ] The document record and the stored file exist, and the tenant is provisioned if it wasn't before
- [ ] Unsupported file types and over-size files are rejected with a clear 4xx response
- [ ] A submission missing orgId or phoneNumber is rejected
- [ ] Re-posting the same idempotency key does not create a duplicate document
- [ ] An optional pre-supplied text is stored for later stages
- [ ] DocumentReceived and FileStored audit events are recorded for the document

## Change note (2026-09-08): identity-based intake auth
`POST /v1/documents` no longer accepts `orgId`, `phoneNumber`, or a shared `X-Service-Key`. It now requires truAuth authentication (`get_auth_context`), accepting either a `Cookie` or an `X-Api-Key` header; the org and submitter are derived from the authenticated user's identity. `service_api_key` config removed.