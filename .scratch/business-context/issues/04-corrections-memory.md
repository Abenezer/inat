# 04: Corrections-memory for extraction (deferred)

**What to build:** (deferred idea, captured in a grilling session.) Persist the
diff between initial extraction and final approved metadata on approval, count
recurring corrections per org, and inject the top corrections into the
metadata extraction prompt as a "frequent conventions" block — plain
aggregation, no extra LLM call, no UI.

**Deferred, not ready to build.** The correction data does not exist yet in
volume, so a frequency-based memory would be noise. Revisit once the business
context feature is live and real corrections accumulate; by then the first
slice may be well-informed small work.

**Blocked by:** 03 (injection plumbing establishes where such a block would go)

**Status:** needs-triage
