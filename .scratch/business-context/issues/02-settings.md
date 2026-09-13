# 02: Business context as an org setting

**What to build:** An admin stores free-text context about their business
(name, customers, vendors, conventions) through the existing admin settings
API. GET returns the stored text, or a starter template with commented
placeholder sections when nothing is stored yet, so future UIs and
integrators read the template from the same place. PUT accepts the text and
rejects anything longer than 4,000 characters with a clear error. Notes are
commented in the template; the business name is not among them because the
system provides it.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [ ] GET `/v1/settings` includes `businessContext` and
  `businessContextTemplate`.
- [ ] PUT `/v1/settings` accepts `businessContext` (optional, partial updates
  keep working for the other fields) and enforces the 4,000-character cap.
- [ ] Empty/unset context is stored as absent; GET then returns the template,
  not an empty string.
- [ ] Still admin-only via the existing settings auth.
- [ ] Covered by tests.
