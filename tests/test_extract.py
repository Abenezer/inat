from tests.helpers import classify_as, stored_document, submit, text_pdf


async def test_text_layer_pdf_extracts_text_and_audits(client, container) -> None:
    classify_as(container, doc_type="incoming_invoice")
    resp = await submit(
        client, container,
        data=text_pdf("INVOICE #2026-001 from ACME Corp"),
        content_type="application/pdf",
        filename="invoice.pdf",
    )
    assert resp.status_code == 202
    await container.broker.wait_all()

    stored = await stored_document(container, resp)
    assert "INVOICE #2026-001" in stored["extracted_text"]
    assert not container.llm.ocr_calls, "text layer should not trigger OCR"
    actions = [a["action"] for a in stored["audit"]]
    assert "TextExtracted" in actions
    assert all(u["step"] != "ocr" for u in stored["llm_usage"])


async def test_image_uses_ocr_through_llm_seam(client, container) -> None:
    classify_as(container, doc_type="incoming_invoice")
    resp = await submit(
        client, container,
        data=b"\xff\xd8\xff\xe0 fake-jpeg-bytes",
        content_type="image/jpeg",
        filename="scan.jpg",
    )
    assert resp.status_code == 202
    await container.broker.wait_all()

    stored = await stored_document(container, resp)
    assert stored["extracted_text"] == container.llm.ocr_text
    assert len(container.llm.ocr_calls) == 1
    assert container.llm.ocr_calls[0][1] == "image/jpeg"

    assert [u["step"] for u in stored["llm_usage"]] == [
        "ocr",
        "classification",
        "metadata",
        "summary",
    ]
    assert stored["llm_usage"][0]["model"] == "fake-model"


async def test_mislabeled_image_sniffs_bytes_and_uses_ocr(client, container) -> None:
    classify_as(container, doc_type="incoming_invoice")
    resp = await submit(
        client, container,
        data=b"\xff\xd8\xff\xe0 fake-jpeg-bytes",
        content_type="application/pdf",
        filename="scan.jpg",
    )
    assert resp.status_code == 202
    await container.broker.wait_all()

    stored = await stored_document(container, resp)
    assert stored["status"] == "PendingReview"
    assert stored["extracted_text"] == container.llm.ocr_text
    assert len(container.llm.ocr_calls) == 1
    assert container.llm.ocr_calls[0][1] == "image/jpeg"


async def test_textless_pdf_falls_back_to_ocr(client, container) -> None:
    resp = await submit(
        client, container,
        data=text_pdf(""),
        content_type="application/pdf",
        filename="scan.pdf",
    )
    await container.broker.wait_all()

    stored = await stored_document(container, resp)
    assert stored["extracted_text"] == container.llm.ocr_text
    assert len(container.llm.ocr_calls) == 1
    assert container.llm.ocr_calls[0][1] == "application/pdf"
    assert stored["llm_usage"][0]["step"] == "ocr"


async def test_pdf_with_generic_content_type_still_uses_text_layer(client, container) -> None:
    resp = await submit(
        client, container,
        data=text_pdf("INVOICE #2026-001 from ACME Corp"),
        content_type="application/octet-stream",
        filename="invoice.pdf",
    )
    await container.broker.wait_all()

    stored = await stored_document(container, resp)
    assert "INVOICE #2026-001" in stored["extracted_text"]
    assert not container.llm.ocr_calls


async def test_pre_supplied_text_skips_extraction(client, container) -> None:
    resp = await submit(
        client, container,
        data=text_pdf("INVOICE #2026-001 from ACME Corp"),
        content_type="application/pdf",
        filename="invoice.pdf",
        text="PRE-SUPPLIED OCR TEXT",
    )
    await container.broker.wait_all()

    stored = await stored_document(container, resp)
    assert stored["extracted_text"] == "PRE-SUPPLIED OCR TEXT"
    assert not container.llm.ocr_calls


async def test_extraction_failure_marks_failed_and_keeps_file(client, container) -> None:
    resp = await submit(
        client, container,
        data=b"not-a-real-pdf",
        content_type="application/pdf",
        filename="broken.pdf",
    )
    assert resp.status_code == 202
    await container.broker.wait_all()

    stored = await stored_document(container, resp)
    assert stored["status"] == "Failed"
    assert stored["file_ref"] is not None
    assert container.storage.objects, "stored file must be kept on failure"
    actions = [a["action"] for a in stored["audit"]]
    assert actions[-1] == "TextExtractionFailed"


async def test_ocr_returning_no_text_marks_failed(client, container) -> None:
    container.llm.ocr_text = "   "
    resp = await submit(
        client, container,
        data=b"\xff\xd8\xff\xe0 fake-jpeg-bytes",
        content_type="image/jpeg",
        filename="blank.jpg",
    )
    await container.broker.wait_all()

    stored = await stored_document(container, resp)
    assert stored["status"] == "Failed"
    assert stored["file_ref"] is not None