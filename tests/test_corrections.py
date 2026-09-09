import pytest

from inat.ports import AuthContext
from tests.helpers import pending_review_document, stored_document

COOKIE = {"Cookie": "session=abc"}
MEMBER = AuthContext(auth_id="user-1", org_id="org-cdt", roles=("member",))


@pytest.fixture(autouse=True)
def _member(container):
    container.auth.auth = MEMBER


async def test_correct_persists_field_and_marks_human_corrected(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]
    container.llm.response = "corrected summary"

    result = await client.post(
        f"/v1/review/{doc_id}/correct",
        json={"fields": {"supplierName": "ACME Corp"}},
        headers=COOKIE,
    )

    assert result.status_code == 200
    assert result.json() == {
        "documentId": doc_id,
        "status": "PendingReview",
        "humanCorrected": True,
    }
    stored = await stored_document(container, resp)
    assert stored["metadata"]["supplierName"] == "ACME Corp"
    assert stored["metadata"]["invoiceNumber"] == "fake-value"
    assert stored["human_corrected"] is True
    assert stored["summary"] == "corrected summary"
    assert len([u for u in stored["llm_usage"] if u["step"] == "summary"]) == 2
    applied = [a for a in stored["audit"] if a["action"] == "CorrectionsApplied"]
    assert len(applied) == 1
    assert applied[0]["actor"] == "user-1"
    assert "time" in applied[0]
    assert applied[0]["changes"] == [
        {"field": "supplierName", "before": "fake-value", "after": "ACME Corp"},
        {"field": "summary", "before": "fake-llm-response", "after": "corrected summary"},
    ]


async def test_correct_invalid_value_rejected_without_changing_document(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]
    before = await stored_document(container, resp)

    result = await client.post(
        f"/v1/review/{doc_id}/correct", json={"fields": {"amount": "not-a-number"}}, headers=COOKIE
    )

    assert result.status_code == 422
    stored = await stored_document(container, resp)
    assert stored["metadata"] == before["metadata"]
    assert stored["summary"] == before["summary"]
    assert stored["human_corrected"] is False
    assert [a for a in stored["audit"] if a["action"] == "CorrectionsApplied"] == []


async def test_correct_unknown_field_rejected(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]

    result = await client.post(
        f"/v1/review/{doc_id}/correct", json={"fields": {"bogus": "x"}}, headers=COOKIE
    )

    assert result.status_code == 422
    stored = await stored_document(container, resp)
    assert "bogus" not in stored["metadata"]
    assert stored["human_corrected"] is False


async def test_correct_requires_session_and_pending_status(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]

    assert (
        await client.post(f"/v1/review/{doc_id}/correct", json={"fields": {"supplierName": "x"}})
    ).status_code == 401

    approved = await client.post(f"/v1/review/{doc_id}/approve", headers=COOKIE)
    assert approved.status_code == 200
    assert (
        await client.post(
            f"/v1/review/{doc_id}/correct", json={"fields": {"supplierName": "x"}}, headers=COOKIE
        )
    ).status_code == 409


async def test_correct_allowed_on_failed_dispatch(client, container) -> None:
    container.auth.auth = AuthContext(
        auth_id="admin-1", org_id="org-cdt", roles=("admin",), name="Ada Admin"
    )
    erp_url = "http://erp.example/hook"
    created = await client.post(
        "/v1/connectors",
        json={"name": "erp", "url": erp_url, "apiKey": "k", "documentTypes": ["incoming_invoice"]},
        headers=COOKIE,
    )
    assert created.status_code == 201
    container.webhook.failures[erp_url] = 99

    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]
    await client.post(f"/v1/review/{doc_id}/approve", headers=COOKIE)
    await container.broker.wait_all()
    stored = await stored_document(container, resp)
    assert stored["status"] == "DispatchFailed"

    container.llm.response = "failed-doc summary"
    result = await client.post(
        f"/v1/review/{doc_id}/correct",
        json={"fields": {"supplierName": "Corrected Corp"}},
        headers=COOKIE,
    )

    assert result.status_code == 200
    assert result.json()["status"] == "DispatchFailed"
    stored = await stored_document(container, resp)
    assert stored["metadata"]["supplierName"] == "Corrected Corp"
    assert stored["human_corrected"] is True


async def test_change_type_reextracts_against_new_schema(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]
    container.llm.response = "contract summary"

    result = await client.post(
        f"/v1/review/{doc_id}/change-type", json={"documentType": "contract"}, headers=COOKIE
    )

    assert result.status_code == 200
    assert result.json() == {
        "documentId": doc_id,
        "status": "PendingReview",
        "documentType": "contract",
    }
    stored = await stored_document(container, resp)
    assert stored["document_type"] == "contract"
    assert set(stored["metadata"]) == {"counterpartyName", "startDate", "endDate", "amount"}
    assert stored["summary"] == "contract summary"
    changed = [a for a in stored["audit"] if a["action"] == "TypeChanged"]
    assert len(changed) == 1
    assert changed[0]["actor"] == "user-1"
    assert changed[0]["from_type"] == "incoming_invoice"
    assert changed[0]["to_type"] == "contract"


async def test_change_type_unknown_rejected_without_changing_document(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]

    result = await client.post(
        f"/v1/review/{doc_id}/change-type", json={"documentType": "nope"}, headers=COOKIE
    )

    assert result.status_code == 404
    stored = await stored_document(container, resp)
    assert stored["document_type"] == "incoming_invoice"
    assert stored["status"] == "PendingReview"
    assert [a for a in stored["audit"] if a["action"] == "TypeChanged"] == []
