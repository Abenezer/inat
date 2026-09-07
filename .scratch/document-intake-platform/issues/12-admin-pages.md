# 12: Admin pages

**What to build:** The web admin surface under truAuth auth (owner/admin roles): a connectors page (create/edit/disable webhook connectors), a document types page (create custom types with field-list schemas, view system types), and a settings page (notificationPhone editable by admins; storageConfig operator-only). These pages call the admin APIs and give a tenant self-serve configuration without other tooling.

**Blocked by:** 10 (corrections + change type), 11 (dispatch).

**Status:** ready-for-agent

- [ ] An owner/admin can create, edit, and disable connectors from the page
- [ ] An owner/admin can create custom document types with field-list schemas from the page
- [ ] A new custom type becomes available as a classification candidate and review choice
- [ ] A settings page reads and updates the tenant's notificationPhone
- [ ] storageConfig is visible to operators only (tenant admins cannot modify it)
- [ ] Non-admin members cannot reach admin pages

**Decisions:**
- Like tickets 09/11, the deliverable is the JSON admin APIs the pages call, not HTML: connector CRUD (ticket 11), settings read/update (ticket 08), and document-type list/create (this ticket). All truAuth-gated (owner/admin for admin APIs, any member for review).
- Custom types flow into classification candidates and change-type choices with no extra wiring, since both read the tenant's `document_types`.
- The types endpoints provision the tenant on first admin visit, matching the spec's "first intake or first admin session" rule (previously only intake provisioned).
- storageConfig stays operator-only by omission: the tenant settings API accepts only `notificationPhone` (extras ignored), so there is no tenant path to read or modify storage credentials.