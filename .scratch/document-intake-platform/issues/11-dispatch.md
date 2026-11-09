# 11: Dispatch

**What to build:** Delivery to business systems. A connector admin API manages per-tenant webhook connectors (name, URL, truAuth API key, enabled, document types). On approval a dispatch job fans out to every enabled connector whose document types include the document's type, posting the payload `{ documentId, documentType, metadata, summary, extractedText, submittedBy, orgId, fileUrl }` with the fileUrl a presigned URL from the tenant's storage config, authenticated by the connector's truAuth API key. Dispatch retries 5 times with exponential backoff; success sets Completed, exhausted retries set DispatchFailed (terminal) with a manual retry-dispatch action available to a reviewer. DispatchStarted, DispatchSucceeded, and DispatchFailed audit events are recorded, and catch notifies the notificationPhone on success and failure.

**Blocked by:** 09 (review: view + approve/reject).

**Status:** ready-for-agent

- [ ] Connectors can be created, updated, disabled, and listed per tenant
- [ ] Approval dispatches to every enabled connector matching the document's type (fan-out)
- [ ] The dispatch payload contains all fields including a presigned fileUrl
- [ ] A target receives the payload authenticated with the connector's truAuth API key
- [ ] A failing target is retried with backoff and the document becomes Completed on success
- [ ] Exhausted retries set DispatchFailed (terminal), audit it, and notify the notificationPhone
- [ ] Retry dispatch re-enters the dispatch job for a DispatchFailed document
- [ ] DispatchStarted, DispatchSucceeded, DispatchFailed audit events are recorded

**Decisions:**
- Connectors live in the tenant database (`connectors` collection), not the system database the spec's tenancy paragraph names — same pattern as document types and settings (tickets 02/08), keeping org isolation free via tenant-DB scoping.
- Webhook delivery goes through a `WebhookClient` port faked in tests (`FakeWebhook` captures payloads and replays scripted failures); no live stub HTTP servers. Retry loop lives inside the job (5 attempts, exponential backoff, base delay configurable via `INAT_DISPATCH_RETRY_BASE_SECONDS`, 0 in tests).
- Only transient failures retry: 5xx, 408, 429 and transport errors get another attempt; other 4xx (e.g. efoy's 409 when an invoice number belongs to another customer) fail immediately and land in DispatchFailed for manual resolution. The presigned `fileUrl` expiry is sized to cover the whole retry window, since the target reuses that URL across attempts.
- Targets are authenticated with an `X-API-Key` header carrying the connector's truAuth API key (assumed contract; truAuth api-keys doc not available in this repo).
- Approval enqueues the dispatch job; approve tests capture the submission instead of running the job, because the memory broker executes kiq'd tasks eagerly in the background.
- Approving with no matching connectors completes the document with empty dispatch results. No connector DELETE endpoint (ticket lists create/update/disable/list only).