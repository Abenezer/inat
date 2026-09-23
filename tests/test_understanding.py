from httpx import Response

from tests.helpers import classify_as, stored_document, submit, text_pdf


async def _process_text_pdf(client, container) -> Response:
    resp = await submit(
        client, container,
        data=text_pdf("INVOICE #2026-001 from ACME Corp for 5000.00 EUR"),
        content_type="application/pdf",
        filename="invoice.pdf",
    )
    assert resp.status_code == 202
    await container.broker.wait_all()
    return resp


async def test_processed_document_reaches_pending_review(client, container) -> None:
    classify_as(container, doc_type="incoming_invoice")
    resp = await _process_text_pdf(client, container)

    stored = await stored_document(container, resp)
    assert stored["status"] == "PendingReview"
    assert stored["document_type"] == "incoming_invoice"
    assert stored["confidence"] == 0.95
    assert stored["summary"] == container.llm.response

    assert set(stored["metadata"]) == {
        "supplierName",
        "supplierTin",
        "invoiceNumber",
        "mrc",
        "date",
        "amount",
        "category",
        "lineItems",
    }
    assert stored["metadata"]["supplierName"] == "fake-value"
    assert stored["metadata"]["amount"] == "1.00"

    actions = [a["action"] for a in stored["audit"]]
    for event in ("Classified", "MetadataExtracted", "SummaryGenerated"):
        assert event in actions

    assert [u["step"] for u in stored["llm_usage"]] == [
        "classification",
        "metadata",
        "summary",
    ]


async def test_classification_never_uses_unknown_type(client, container) -> None:
    classify_as(container, doc_type="not_a_real_type")
    resp = await _process_text_pdf(client, container)

    stored = await stored_document(container, resp)
    assert stored["status"] == "Failed"
    actions = [a["action"] for a in stored["audit"]]
    assert actions[-1] == "UnderstandingFailed"


async def test_classification_cannot_use_another_tenants_type(client, container) -> None:
    await container.tenancy.provision("org-other")
    await container.mongo.tenant_db("org-other")["document_types"].insert_one(
        {
            "code": "custom_thing",
            "name": "Custom Thing",
            "is_system": False,
            "fields": [],
        }
    )
    classify_as(container, doc_type="custom_thing")
    resp = await _process_text_pdf(client, container)

    stored = await stored_document(container, resp)
    assert stored["status"] == "Failed"
    assert stored["document_type"] is None or stored["document_type"] != "custom_thing"


async def test_summary_is_prose(client, container) -> None:
    classify_as(container, doc_type="incoming_invoice")
    resp = await _process_text_pdf(client, container)

    stored = await stored_document(container, resp)
    assert isinstance(stored["summary"], str)
    assert len(stored["summary"].strip()) > 0


async def test_partial_metadata_reaches_pending_review_with_gaps_flagged(
    client, container
) -> None:
    classify_as(container, doc_type="incoming_invoice")
    container.llm.partial_payload = {
        "supplierName": "Barkot M Trading PLC",
        "invoiceNumber": None,
        "date": "2026-09-05",
        "amount": "25875",
    }
    resp = await _process_text_pdf(client, container)

    stored = await stored_document(container, resp)
    assert stored["status"] == "PendingReview"
    assert stored["document_type"] == "incoming_invoice"
    assert stored["metadata"]["supplierName"] == "Barkot M Trading PLC"
    assert stored["metadata"]["invoiceNumber"] is None
    assert stored["summary"] == container.llm.response

    actions = [a["action"] for a in stored["audit"]]
    assert "MetadataPartial" in actions
    assert "UnderstandingFailed" not in actions
    partial = next(a for a in stored["audit"] if a["action"] == "MetadataPartial")
    assert partial["missingFields"] == ["invoiceNumber"]

async def test_classification_prompt_lists_type_descriptions(client, container) -> None:
    classify_as(container, doc_type="incoming_invoice")
    resp = await _process_text_pdf(client, container)

    assert resp.status_code == 202
    stored = await stored_document(container, resp)
    assert stored["status"] == "PendingReview"

    _, user = container.llm.extract_calls[0]
    assert (
        "- outgoing_invoice: Outgoing Invoice — A sales invoice this business "
        "issued to its own customer" in user
    )


async def test_metadata_prompt_carries_todays_date(client, container) -> None:
    classify_as(container, doc_type="incoming_invoice")
    resp = await _process_text_pdf(client, container)

    assert resp.status_code == 202
    _, user = container.llm.extract_calls[1]
    assert "Today's date:" in user
