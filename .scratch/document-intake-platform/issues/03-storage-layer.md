# 03: Storage layer

**What to build:** Per-tenant file storage. Each tenant's settings may carry a storageConfig (bucket, endpoint, access key, secret key, region, path-style flag) pointing at its own S3-compatible storage; when a tenant has none, operations fall back to a platform-default MinIO configured from the environment. The layer provides put, read, and presigned-URL operations used by every later ticket, and stores `fileRef` as `{ bucket, objectKey }` with provider-agnostic object keys (`{yyyy}/{mm}/{uuid}/{filename}`).

**Blocked by:** 02 (tenancy foundation).

**Status:** ready-for-agent

- [ ] A file can be stored and read back for a tenant with no storage config (platform-default fallback)
- [ ] A tenant with a storageConfig stores and reads files against its own configured endpoint/bucket
- [ ] Object keys follow the provider-agnostic `{yyyy}/{mm}/{uuid}/{filename}` layout
- [ ] `fileRef` on a document contains only `{ bucket, objectKey }`; endpoint/credentials are resolved from tenant settings at operation time
- [ ] Presigned URLs are minted from the tenant's own storage config with a 15-minute expiry
- [ ] Missing buckets/credentials produce a clear, auditable failure rather than a crash