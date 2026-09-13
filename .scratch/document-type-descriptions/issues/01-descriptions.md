# 01: Document type descriptions for better classification

**What to build:** An admin defines a document type together with a short
description of what the type is, and every tenant's system types carry
platform-written descriptions. When a document is classified, the LLM sees
each type as `code: name — description`, so it can tell
`outgoing_invoice` (we sold, customer owes us) from `incoming_invoice`
(we were sold, we owe) even when the documents look alike. Types with no
description render exactly as today. System type descriptions are platform
constants and cannot be overridden per org.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [ ] `DocumentType` carries a description; system types ship with real
  disambiguating descriptions, empty by default elsewhere.
- [ ] Document-type payloads include the description; creating a custom type
  accepts one (default empty, 1,000-character cap).
- [ ] Existing tenants receive system descriptions on the next provision.
- [ ] The classification prompt's type list uses `code: name — description`,
  omitting the suffix when the description is empty.
- [ ] Covered by tests (classifier sees descriptions; empty renders unchanged).
