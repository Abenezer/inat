from httpx import Response


def _pdf(text: str) -> bytes:
    content = f"BT /F1 24 Tf 100 700 Td ({text}) Tj ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for i, body in enumerate(objects):
        offsets.append(len(out))
        out += f"{i + 1} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return bytes(out)


def _multipart(data: bytes, *, content_type: str, filename: str, **form) -> tuple[dict, dict]:
    fields = {"orgId": "org-cdt", "phoneNumber": "+15550001", **form}
    files = {"file": (filename, data, content_type)}
    return fields, files


async def _submit(client, container, *, data, content_type, filename, **form) -> Response:
    fields, files = _multipart(data, content_type=content_type, filename=filename, **form)
    return await client.post(
        "/v1/documents",
        data=fields,
        files=files,
        headers={"X-Service-Key": container.config.service_api_key},
    )


async def _stored(container, resp: Response) -> dict:
    return await container.mongo.documents("org-cdt").find_one(
        {"_id": resp.json()["documentId"]}
    )


async def test_text_layer_pdf_extracts_text_and_audits(client, container) -> None:
    resp = await _submit(
        client, container,
        data=_pdf("INVOICE #2026-001 from ACME Corp"),
        content_type="application/pdf",
        filename="invoice.pdf",
    )
    assert resp.status_code == 202
    await container.broker.wait_all()

    stored = await _stored(container, resp)
    assert "INVOICE #2026-001" in stored["extracted_text"]
    assert stored["status"] == "Processing"
    assert not container.llm.ocr_calls, "text layer should not trigger OCR"
    actions = [a["action"] for a in stored["audit"]]
    assert actions[-1] == "TextExtracted"
    assert stored["llm_usage"] == []


async def test_image_uses_ocr_through_llm_seam(client, container) -> None:
    resp = await _submit(
        client, container,
        data=b"\xff\xd8\xff\xe0 fake-jpeg-bytes",
        content_type="image/jpeg",
        filename="scan.jpg",
    )
    assert resp.status_code == 202
    await container.broker.wait_all()

    stored = await _stored(container, resp)
    assert stored["extracted_text"] == container.llm.ocr_text
    assert stored["status"] == "Processing"
    assert len(container.llm.ocr_calls) == 1
    assert container.llm.ocr_calls[0][1] == "image/jpeg"

    usage = stored["llm_usage"]
    assert len(usage) == 1
    assert usage[0]["step"] == "ocr"
    assert usage[0]["model"] == "fake-model"
    assert set(usage[0]) >= {"prompt_tokens", "completion_tokens", "latency_ms", "cost"}


async def test_textless_pdf_falls_back_to_ocr(client, container) -> None:
    resp = await _submit(
        client, container,
        data=_pdf(""),
        content_type="application/pdf",
        filename="scan.pdf",
    )
    await container.broker.wait_all()

    stored = await _stored(container, resp)
    assert stored["extracted_text"] == container.llm.ocr_text
    assert len(container.llm.ocr_calls) == 1
    assert container.llm.ocr_calls[0][1] == "application/pdf"
    assert stored["llm_usage"][0]["step"] == "ocr"


async def test_pdf_with_generic_content_type_still_uses_text_layer(client, container) -> None:
    resp = await _submit(
        client, container,
        data=_pdf("INVOICE #2026-001 from ACME Corp"),
        content_type="application/octet-stream",
        filename="invoice.pdf",
    )
    await container.broker.wait_all()

    stored = await _stored(container, resp)
    assert "INVOICE #2026-001" in stored["extracted_text"]
    assert not container.llm.ocr_calls


async def test_pre_supplied_text_skips_extraction(client, container) -> None:
    resp = await _submit(
        client, container,
        data=_pdf("INVOICE #2026-001 from ACME Corp"),
        content_type="application/pdf",
        filename="invoice.pdf",
        text="PRE-SUPPLIED OCR TEXT",
    )
    await container.broker.wait_all()

    stored = await _stored(container, resp)
    assert stored["extracted_text"] == "PRE-SUPPLIED OCR TEXT"
    assert not container.llm.ocr_calls


async def test_extraction_failure_marks_failed_and_keeps_file(client, container) -> None:
    resp = await _submit(
        client, container,
        data=b"not-a-real-pdf",
        content_type="application/pdf",
        filename="broken.pdf",
    )
    assert resp.status_code == 202
    await container.broker.wait_all()

    stored = await _stored(container, resp)
    assert stored["status"] == "Failed"
    assert stored["file_ref"] is not None
    assert container.storage.objects, "stored file must be kept on failure"
    actions = [a["action"] for a in stored["audit"]]
    assert actions[-1] == "TextExtractionFailed"


async def test_ocr_returning_no_text_marks_failed(client, container) -> None:
    container.llm.ocr_text = "   "
    resp = await _submit(
        client, container,
        data=b"\xff\xd8\xff\xe0 fake-jpeg-bytes",
        content_type="image/jpeg",
        filename="blank.jpg",
    )
    await container.broker.wait_all()

    stored = await _stored(container, resp)
    assert stored["status"] == "Failed"
    assert stored["file_ref"] is not None