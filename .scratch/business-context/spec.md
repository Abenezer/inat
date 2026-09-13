# Business context (spec)

Outcome of a grilling session. Gives the LLM per-org context (business, customers,
vendors, terminology) so classification, metadata extraction, and summaries land
more accurately.

## Decisions

- **Term**: business context (glossary in `CONTEXT.md`). Distinct from
  *Organization* (the tenant identity).
- **Business name**: system-owned. Sourced from truAuth's `user.orgName` in the
  session response, cached in a system-db `orgs` doc at session sync so worker
  tasks (org_id only, no auth context) can read it. Self-heals on the next
  authenticated request. Admins never set it.
- **Free text**: per-org `businessContext`, edited by admins, API-only for now
  (the React app is reviewer-facing; admin UI comes later).
  - Lives on the tenant `settings` doc, served through the existing
    `/v1/settings` GET/PUT (`require_admin`).
  - GET returns `businessContextTemplate` alongside so future UI reads one place.
  - Hard cap 4,000 characters at save.
  - Starter template has commented placeholder sections (customers, vendors,
    notes); business name is not a placeholder because the system owns it.
- **Injection**: a labeled section appended to the system prompt of every LLM
  surface: intake classification, intake metadata extraction, change-type
  re-extraction (`POST /{id}/change-type`), and summary. Composed as
  `Business name: <name>` first (when known), then the free text. Read fresh at
  every call; no snapshotting. Skipped entirely when there is no name and no
  free text; prompts stay byte-identical to today in the empty case.
- **Effect timing**: documents processed after saving. No re-run mechanism for
  existing documents; a context updated mid-review improves the next
  re-extraction immediately.
- **Out of scope**: review-card/dispatch surfacing, admin UI, automated
  corrections-memory (deferred — see issues/04).
