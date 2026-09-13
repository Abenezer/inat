# 03: Inject the business context into every LLM call

**What to build:** While a document is being understood — classified, its
metadata extracted (on intake and again when a reviewer changes its type), and
summarized — the LLM also sees the org's business context: `Business name:`
from the org-name cache first, then the admin's free text. The section is a
labeled block appended to the existing system prompt of each call, read fresh
at every call so an update takes effect immediately. When there is nothing to
inject (no context, unknown name) the prompts stay exactly as they are today.

**Blocked by:** 01 (business name cache), 02 (settings storage)

**Status:** resolved

- [ ] Intake classification, intake metadata extraction, change-type
  re-extraction, and summary all receive the business context section.
- [ ] Composition: `Business name: <name>` line first when the cache knows it,
  then the free text; a single separator before the existing prompt body.
- [ ] Fresh read per call (no snapshotting of the setting).
- [ ] Empty case: no name and no text means prompts are byte-identical to
  before, and no extra LLM usage is recorded.
- [ ] Covered by tests (a stubbed LLM captures the system prompts).
