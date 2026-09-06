from httpx import Response

from inat.understanding import ClassificationResponse


def classify_as(container, *, doc_type: str, confidence: float = 0.95) -> None:
    container.llm.structured[ClassificationResponse] = {
        "document_type": doc_type,
        "confidence": confidence,
    }


def text_pdf(text: str) -> bytes:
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


def multipart(
    *,
    org_id: str = "org-cdt",
    phone: str = "+15550001",
    key: str | None = None,
    text: str | None = None,
    filename: str = "inv.pdf",
    data: bytes = b"%PDF-1.4 fake",
    content_type: str = "application/pdf",
) -> tuple[dict, dict]:
    form = {"orgId": org_id, "phoneNumber": phone}
    if key is not None:
        form["idempotencyKey"] = key
    if text is not None:
        form["text"] = text
    files = {"file": (filename, data, content_type)}
    return form, files


async def submit(client, container, **overrides) -> Response:
    form, files = multipart(**overrides)
    return await client.post(
        "/v1/documents",
        data=form,
        files=files,
        headers={"X-Service-Key": container.config.service_api_key},
    )


async def stored_document(container, resp: Response, *, org_id: str = "org-cdt") -> dict:
    return await container.mongo.documents(org_id).find_one({"_id": resp.json()["documentId"]})


async def pending_review_document(
    client, container, *, doc_type: str = "incoming_invoice"
) -> Response:
    classify_as(container, doc_type=doc_type)
    resp = await submit(
        client,
        container,
        data=text_pdf("INVOICE #2026-001 from ACME Corp"),
        content_type="application/pdf",
        filename="invoice.pdf",
    )
    assert resp.status_code == 202
    await container.broker.wait_all()
    return resp