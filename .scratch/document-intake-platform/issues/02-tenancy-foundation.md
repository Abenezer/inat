# 02: Tenancy foundation

**What to build:** The multi-tenant core: a system database holding tenants, users, and connectors; lazy tenant provisioning — the first time the platform sees an orgId (first intake or first admin session) it creates the tenant database seeded with the seven system document types and a settings record; the document record model; and per-tenant human-readable document IDs (`DOC-YYYY-NNNNNN`) generated from atomic counters alongside opaque UUID primary keys.

**Blocked by:** 01 (scaffold + test seam).

**Status:** ready-for-agent

- [ ] A tenant database is created on first sight of an unknown orgId, seeded with 7 system document types and a settings record
- [ ] A repeated provisioning call for the same orgId is a no-op
- [ ] System DB collections (tenants, users, connectors) exist with orgId-scoped records
- [ ] Each tenant gets its own sequential `DOC-YYYY-NNNNNN` sequence independent of other tenants
- [ ] Document records carry a UUID primary key distinct from the human-readable ID
- [ ] Tenant databases are isolated: operations on one tenant never read or write another's data