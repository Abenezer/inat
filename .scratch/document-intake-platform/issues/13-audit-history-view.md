# 13: Audit history view

**What to build:** The complete audit trail is visible to a reviewer on the review page: every event from DocumentReceived through dispatch (received, stored, extracted, classified, metadata extracted, summary generated, review requested, approved, rejected, type changed, corrections applied, dispatch started/succeeded/failed) with its actor and timestamp, served by a query endpoint.

**Blocked by:** 11 (dispatch).

**Status:** ready-for-agent

- [ ] A document's full audit trail is returned by a query endpoint, ordered by time
- [ ] The review page renders the audit trail
- [ ] Audit events from all stages (received through dispatched/failed) are present once they have occurred
- [ ] Audit records are scoped to the document's tenant

**Decisions:**
- Dedicated `GET /review/{id}/audit` query endpoint (member-visible, tenant-scoped, sorted by time) rather than embedding the trail in the review payload; the review page renders it from this endpoint, same JSON precedent as earlier tickets.