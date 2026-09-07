# 10: Corrections + change type

**What to build:** Review-time corrections on the web. A correct action accepts field edits for the document's type; edits pass schema validation, mark the document human_corrected, regenerate the summary, and record a CorrectionsApplied audit event with before/after values and the acting reviewer. A change-type action lets the reviewer pick another of the tenant's types, re-extracting metadata against the new schema and recording a TypeChanged audit event.

**Blocked by:** 09 (review: view + approve/reject).

**Status:** ready-for-agent

- [ ] Editing a field through the correct action persists and is schema-validated
- [ ] After a correction the summary is regenerated and the document is marked human_corrected
- [ ] The CorrectionsApplied audit event records field, before/after values, actor, and time
- [ ] An invalid correction (fails schema validation) is rejected without changing the document
- [ ] Change type re-extracts metadata against the new type's schema and records TypeChanged
- [ ] Change type to an unknown type is rejected