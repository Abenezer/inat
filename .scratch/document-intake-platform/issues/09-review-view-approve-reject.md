# 09: Review: view + approve/reject

**What to build:** The web review surface. Requests authenticate through the truAuth session cookie (validated via the auth seam, faked in tests). The review page shows the document's summary, extracted metadata, confidence, and the original file (via a presigned URL from the storage layer). Approve moves the document from PendingReview to Approved; Reject moves it to Rejected (terminal, file kept). Approved and Rejected audit events record the actor.

**Blocked by:** 08 (review notifications).

**Status:** ready-for-agent

- [ ] A valid truAuth session can view a PendingReview document's details
- [ ] An unauthenticated request is redirected/denied (401/redirect)
- [ ] Approving a document sets it to Approved with an audit event naming the actor
- [ ] Rejecting a document sets it to Rejected (terminal) with the file retained
- [ ] A member of one org cannot view or act on another org's document
- [ ] Any member of the org can act on its documents- [ ] Approving a document with missing required metadata is blocked (409 naming the fields); the reviewer fills them via correct or discards via reject
