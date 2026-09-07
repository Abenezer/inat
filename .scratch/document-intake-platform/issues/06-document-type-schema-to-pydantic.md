# 06: Document-type schema → Pydantic

**What to build:** The field-list document-type model compiles at runtime into a Pydantic model and an Instructor response model. A document type is `{ name, code, isSystem, schema: [{ field, type (string|number|date|currency|email), label, description, required }] }`. Validation rejects invalid schemas and produces typed instances from sample documents, proving the extraction target is well-formed.

**Blocked by:** 02 (tenancy foundation).

**Status:** ready-for-agent

- [ ] A valid field-list schema compiles into a Pydantic model usable with Instructor
- [ ] Each supported field type validates (string, number, date, currency, email)
- [ ] Required fields are enforced; unknown fields are rejected or ignored by explicit rule
- [ ] An invalid schema (bad type, missing field name) is rejected with a clear error
- [ ] Typed extraction against a compiled model returns schema-conformant data