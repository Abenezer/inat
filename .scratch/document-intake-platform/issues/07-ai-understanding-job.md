# 07: AI understanding job

**What to build:** The pipeline classifies the document against the tenant's document types (extracted text as input), extracts typed metadata via Instructor against the classified type's generated Pydantic model, generates a human-readable summary, and records per-step LLM usage (model, tokens, cost, latency). The document lands in PendingReview with a confidence score. A Classified, MetadataExtracted, and SummaryGenerated audit trail is recorded for each step.

**Blocked by:** 05 (text extraction), 06 (document-type schema → Pydantic).

**Status:** ready-for-agent

- [ ] A processed document reaches PendingReview with a document type, confidence, metadata, and summary
- [ ] Classification picks from the tenant's types (never a type another tenant defines)
- [ ] Metadata conforms to the classified type's schema
- [ ] Summary is human-readable prose
- [ ] Per-step LLM usage (classification, extraction, summary) is recorded on the document
- [ ] Classified, MetadataExtracted, and SummaryGenerated audit events are recorded

## Decisions (explicit deviations from the confirmed design)

- **`UnderstandingFailed` audit event added.** The confirmed audit-event list has no AI-understanding failure event; the pipeline surfaces failures on the document (mirrors ticket 05's `TextExtractionFailed`). A failure in any understanding stage marks the document `Failed` with the stored file intact.
- **Currency metadata persisted as a JSON string.** `Decimal` values are serialized with `model_dump(mode="json")` (JSON has no decimal type), so e.g. `amount: "1.00"`. Downstream consumers (dispatch payload, ticket 11) should parse currency as string/decimal.
- **`instructor max_retries=0`.** A single malformed metadata response (e.g. an extra field under `extra="forbid"`) fails the document rather than silently retrying. Bounded retries are a candidate follow-up; for V1 a clear failure state is preferred to guessing.
- **Real OpenRouter adapter:** OCR of scanned/textless PDFs sends the PDF as a data URL; OpenRouter/Gemini image input is documented for PNG/JPEG only, so PDF OCR may require rendering pages to images in a follow-up. The classify/metadata/summary pipeline runs on the extracted text.- **V1 partial-metadata decision (manual testing 2026-09-07).** A real DRAFT invoice had no invoice number: instructor retries exhaust on the null, and that is a legitimate gap, not a bug. Intake now salvages via one unvalidated fallback call (nulls allowed), stores the partial metadata verbatim, generates the summary from it, and routes to `PendingReview` with a `MetadataPartial` audit event carrying `missingFields`. `UnderstandingFailed`/terminal `Failed` is reserved for hard failures (classification, summary call, fallback itself). Retry budget raised `max_retries=0` → `2` before the fallback kicks in.
