# Document type descriptions (spec)

Gives the classifier a real signal beyond the two-word type name. Decided in a
mini-grill:

- **Description**: a short prose description on `DocumentType` explaining what
  the type is, shown to the classifier. Distinct from *field* descriptions,
  which guide metadata extraction. New glossary-adjacent term: the grilling
  glossary (CONTEXT.md) gets the term.
- System types get baked-in platform descriptions; existing tenants receive
  them on the next provision (system types already re-sync there).
- Orgs cannot override a system type's description; custom types are created
  with one, default empty. Cap 1,000 characters at save (prompt bloat guard).
- Injection: the classification prompt's type list gains
  `- code: name — description`; types with empty descriptions render as before.
- Out of scope: review-UI display, metadata-prompt changes.
