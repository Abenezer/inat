# 08: Review notifications

**What to build:** Notifications through the catch messaging service. A settings endpoint lets an admin set the tenant's notificationPhone (a catchId — a phone number or catch-resolvable id). When a document reaches PendingReview, a ReviewRequested message is sent to the notificationPhone via catch: the review card (type, fields, confidence, summary) with a Review action linking to the review page. A ReviewRequested audit event is recorded.

**Blocked by:** 07 (AI understanding job).

**Status:** ready-for-agent

- [ ] A document reaching PendingReview triggers a catch message to the tenant's notificationPhone
- [ ] The message contains the review card fields and a Review action linking to the review page
- [ ] A tenant with no notificationPhone configured records the review request without failing the pipeline
- [ ] The settings endpoint can set and read the tenant's notificationPhone
- [ ] A ReviewRequested audit event is recorded

## Decisions (explicit deviations from the confirmed design)

- **Notification is best-effort.** A catch delivery failure is logged and swallowed so it never fails the pipeline (the document is already `PendingReview`); the `ReviewRequested` audit event is recorded regardless of delivery, and also when no `notificationPhone` is configured.
- **Review action URL** is derived from a new `INAT_REVIEW_BASE_URL` config (default `http://localhost:8000`) as `{base}/review/{docId}`, matching the spec's `in.truwrk.lo/review/{docId}` shape once set for the environment.
- **Catch contract assumed** (catch/docs/api.md lives in another repo): `POST {catchApiUrl}/messages` with `Authorization: Bearer {catchApiKey}` and body `{recipient, text, actionUrl}`.
- **`provision` now upserts the tenant settings doc** (was `insert_one`) so the settings endpoint can be used before the first intake without provisioning failing.