from uuid import UUID, uuid4

import pytest

from inat.ports import AuthContext
from tests.helpers import pending_review_document, stored_document

COOKIE = {"Cookie": "session=abc"}
MEMBER = AuthContext(auth_id="user-1", org_id="org-cdt", roles=("member",), name="Ann Bee")


@pytest.fixture(autouse=True)
def _member(container):
    container.auth.auth = MEMBER


def _capture_dispatch(container) -> list[dict[str, str]]:
    submitted: list[dict[str, str]] = []

    async def _spy(document_id: UUID, org_id: str) -> None:
        submitted.append({"documentId": str(document_id), "orgId": org_id})

    container.dispatch.submit = _spy
    return submitted


async def test_view_pending_review_document(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]

    view = await client.get(f"/v1/review/{doc_id}", headers=COOKIE)

    assert view.status_code == 200
    body = view.json()
    assert body["documentId"] == doc_id
    assert body["docNumber"].startswith("DOC-")
    assert body["status"] == "PendingReview"
    assert body["documentType"] == "incoming_invoice"
    assert body["metadata"]["supplierName"] == "fake-value"
    assert body["summary"] == "fake-llm-response"
    assert body["confidence"] == 0.95
    assert body["submittedBy"] == "Ann Bee"
    assert body["contentType"] == "application/pdf"
    assert body["fileUrl"].startswith("https://storage.example/")


async def test_view_requires_session(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]

    assert (await client.get(f"/v1/review/{doc_id}")).status_code == 401
    assert (await client.post(f"/v1/review/{doc_id}/approve")).status_code == 401
    assert (await client.post(f"/v1/review/{doc_id}/reject")).status_code == 401


async def test_unknown_document_returns_404(client) -> None:
    assert (await client.get(f"/v1/review/{uuid4()}", headers=COOKIE)).status_code == 404


async def test_approve_sets_approved_with_actor(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]
    submitted = _capture_dispatch(container)

    result = await client.post(f"/v1/review/{doc_id}/approve", headers=COOKIE)

    assert result.status_code == 200
    assert result.json() == {"documentId": doc_id, "status": "Approved"}
    assert submitted == [{"documentId": doc_id, "orgId": "org-cdt"}]
    stored = await stored_document(container, resp)
    assert stored["status"] == "Approved"
    approved = [a for a in stored["audit"] if a["action"] == "Approved"]
    assert [a["actor"] for a in approved] == ["user-1"]


async def test_reject_sets_rejected_and_keeps_file(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]

    result = await client.post(f"/v1/review/{doc_id}/reject", headers=COOKIE)

    assert result.status_code == 200
    assert result.json() == {"documentId": doc_id, "status": "Rejected"}
    stored = await stored_document(container, resp)
    assert stored["status"] == "Rejected"
    assert stored["file_ref"] is not None
    rejected = [a for a in stored["audit"] if a["action"] == "Rejected"]
    assert [a["actor"] for a in rejected] == ["user-1"]


async def test_other_org_cannot_view_or_act(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]

    container.auth.auth = AuthContext(auth_id="user-2", org_id="org-2", roles=("member",))

    assert (await client.get(f"/v1/review/{doc_id}", headers=COOKIE)).status_code == 404
    assert (await client.post(f"/v1/review/{doc_id}/approve", headers=COOKIE)).status_code == 404
    assert (await client.post(f"/v1/review/{doc_id}/reject", headers=COOKIE)).status_code == 404


async def test_any_member_can_approve(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]
    container.auth.auth = AuthContext(auth_id="user-9", org_id="org-cdt", roles=("member",))
    submitted = _capture_dispatch(container)

    result = await client.post(f"/v1/review/{doc_id}/approve", headers=COOKIE)

    assert result.status_code == 200
    assert submitted == [{"documentId": doc_id, "orgId": "org-cdt"}]
    stored = await stored_document(container, resp)
    assert stored["status"] == "Approved"
    approved = [a for a in stored["audit"] if a["action"] == "Approved"]
    assert [a["actor"] for a in approved] == ["user-9"]


async def test_approve_rejects_non_pending_document(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]

    rejected = await client.post(f"/v1/review/{doc_id}/reject", headers=COOKIE)
    assert rejected.status_code == 200

    assert (await client.post(f"/v1/review/{doc_id}/approve", headers=COOKIE)).status_code == 409
    assert (await client.post(f"/v1/review/{doc_id}/reject", headers=COOKIE)).status_code == 409


async def test_approve_blocked_when_required_metadata_missing(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]
    await container.mongo.documents("org-cdt").update_one(
        {"_id": doc_id}, {"$set": {"metadata.invoiceNumber": None}}
    )

    result = await client.post(f"/v1/review/{doc_id}/approve", headers=COOKIE)

    assert result.status_code == 409
    assert "invoiceNumber" in result.json()["detail"]
    stored = await stored_document(container, resp)
    assert stored["status"] == "PendingReview"


async def test_correct_then_approve_completes_partial_document(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]
    await container.mongo.documents("org-cdt").update_one(
        {"_id": doc_id}, {"$set": {"metadata.invoiceNumber": None}}
    )

    corrected = await client.post(
        f"/v1/review/{doc_id}/correct",
        headers=COOKIE,
        json={"fields": {"invoiceNumber": "DRAFT-001"}},
    )
    assert corrected.status_code == 200

    result = await client.post(f"/v1/review/{doc_id}/approve", headers=COOKIE)

    assert result.status_code == 200
    assert result.json()["status"] == "Approved"


async def test_correct_with_summary_saves_it_without_regeneration(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]
    generate_calls: list[str] = []

    async def _spy_generate(document, doc_type, metadata) -> str:
        generate_calls.append("called")
        return "regenerated"

    container.understanding.generate_summary = _spy_generate

    corrected = await client.post(
        f"/v1/review/{doc_id}/correct",
        headers=COOKIE,
        json={"fields": {}, "summary": "Hand-written summary"},
    )
    assert corrected.status_code == 200

    stored = await stored_document(container, resp)
    assert stored["summary"] == "Hand-written summary"
    assert generate_calls == []
    summary_change = [
        c for a in stored["audit"] if a["action"] == "CorrectionsApplied" for c in a["changes"]
        if c["field"] == "summary"
    ]
    assert summary_change == [
        {"field": "summary", "before": "fake-llm-response", "after": "Hand-written summary"}
    ]


async def test_correct_without_summary_regenerates(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]

    corrected = await client.post(
        f"/v1/review/{doc_id}/correct",
        headers=COOKIE,
        json={"fields": {}},
    )
    assert corrected.status_code == 200

    stored = await stored_document(container, resp)
    assert stored["summary"] == "fake-llm-response"
