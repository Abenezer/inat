# 05: Text extraction

**What to build:** The first processing stage. A document in Processing gets its text extracted: from the PDF text layer when present, otherwise via OCR through the LLM seam (Gemini via OpenRouter, faked in tests). The extracted text is stored on the document and a TextExtracted audit event is recorded. A document whose extraction fails surfaces the failure without losing the stored file.

**Blocked by:** 04 (intake endpoint).

**Status:** ready-for-agent

- [ ] A document with a text-layer PDF ends up with extracted text and a TextExtracted audit event
- [ ] A document without a text layer gets text via the OCR path through the LLM seam
- [ ] The extracted text is persisted on the document record
- [ ] Extraction failure marks the document with a clear failure state and keeps the stored file intact
- [ ] LLM usage for the extraction step is recorded on the document

## Decisions (explicit deviations from the confirmed design)

- **`Failed` document status added.** The confirmed status machine (spec) has no processing-failure state; AC #4 requires "a clear failure state" for extraction failures. Added `failed = "Failed"` to `DocumentStatus`. Recovery/retry is a follow-up (mirrors the `DispatchFailed → Retry` precedent).
- **`TextExtractionFailed` audit event added.** The confirmed audit-event list has no extraction-failure event; AC #4 requires surfacing the failure on the document. Added alongside the standard `TextExtracted` event.
- **`content_type` field added to `Document`** (set at intake) as the extraction stage's source of truth for the PDF-vs-image decision; PDF-ness is additionally sniffed from the `%PDF-` magic bytes so a PDF uploaded with a generic content type still hits the text-layer path.
- **Pre-supplied text** satisfies the spec's "OCR can be skipped" story: if the document already carries extracted text, the extraction stage records `TextExtracted` and skips both pypdf and OCR.