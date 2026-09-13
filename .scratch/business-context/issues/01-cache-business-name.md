# 01: Cache the business name from truAuth

**What to build:** An admin or an API client authenticates; the platform already
validates the session with truAuth and syncs the user. From now on that sync
also caches the org's business name (`user.orgName` from
`GET /api/auth/get-session`) against the org, so later processing steps that
only know the org id — like the understanding worker — can look the name up
without an auth context. An updated name on truAuth self-heals into the cache
on the next authenticated request.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [ ] Session sync stores/updates an org record keyed by org id in the system
  db, carrying the business name.
- [ ] A lookup exists that resolves an org id to its cached business name
  (may be None when unknown or never synced).
- [ ] Covered by tests: a session response with a name caches it; a response
  without a name leaves the cache untouched.
