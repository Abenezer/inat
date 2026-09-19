import pytest

from inat.ports import AuthContext
from tests.helpers import pending_review_document, stored_document

COOKIE = {"Cookie": "session=abc"}
MEMBER = AuthContext(auth_id="user-1", org_id="org-cdt", roles=("member",))
ADMIN = AuthContext(auth_id="admin-1", org_id="org-cdt", roles=("admin",))


@pytest.fixture(autouse=True)
def _member(container):
    container.auth.auth = MEMBER


def _actions(trail: list[dict]) -> list[str]:
    return [event["action"] for event in trail]


def _assert_ordered(actions: list[str], *expected: str) -> None:
    start = 0
    for action in expected:
        position = actions.index(action, start)
        start = position + 1


async def _audit(client, doc_id: str) -> list[dict]:
    resp = await client.get(f"/v1/review/{doc_id}/audit", headers=COOKIE)
    assert resp.status_code == 200
    body = resp.json()
    assert body["documentId"] == doc_id
    return body["audit"]


async def test_full_lifecycle_audit_trail(client, container) -> None:
    container.auth.auth = ADMIN
    created = await client.post(
        "/v1/connectors",
        json={
            "name": "erp",
            "url": "http://erp.example/hook",
            "apiKey": "erp-key",
            "documentTypes": ["incoming_invoice"],
        },
        headers=COOKIE,
    )
    assert created.status_code == 201
    container.auth.auth = MEMBER

    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]

    corrected = await client.post(
        f"/v1/review/{doc_id}/correct",
        json={"fields": {"supplierName": "ACME Corp"}},
        headers=COOKIE,
    )
    assert corrected.status_code == 200

    approved = await client.post(f"/v1/review/{doc_id}/approve", headers=COOKIE)
    assert approved.status_code == 200
    await container.broker.wait_all()
    stored = await stored_document(container, resp)
    assert stored["status"] == "Completed"

    trail = await _audit(client, doc_id)
    _assert_ordered(
        _actions(trail),
        "DocumentReceived",
        "FileStored",
        "TextExtracted",
        "Classified",
        "MetadataExtracted",
        "SummaryGenerated",
        "ReviewRequested",
        "CorrectionsApplied",
        "Approved",
        "DispatchStarted",
        "DispatchSucceeded",
    )
    for event in trail:
        assert event["actor"]
        assert event["time"]
    by_action = {event["action"]: event for event in trail}
    assert by_action["Approved"]["actor"] == "user-1"
    assert by_action["CorrectionsApplied"]["actor"] == "user-1"
    assert by_action["CorrectionsApplied"]["changes"] == [
        {"field": "supplierName", "before": "fake-value", "after": "ACME Corp"}
    ]
    started = by_action["DispatchStarted"]
    assert started["connectors"] == ["erp"]
    request = started["requests"][0]
    assert request["connector"] == "erp"
    assert request["url"] == "http://erp.example/hook"
    assert request["payload"]["documentId"] == doc_id
    assert request["payload"]["documentType"] == "incoming_invoice"
    assert request["payload"]["orgId"] == "org-cdt"


async def test_rejected_document_trail(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]

    rejected = await client.post(f"/v1/review/{doc_id}/reject", headers=COOKIE)
    assert rejected.status_code == 200

    trail = await _audit(client, doc_id)
    assert _actions(trail)[-2:] == ["ReviewRequested", "Rejected"]
    assert trail[-1]["actor"] == "user-1"


async def test_audit_scoped_to_tenant_and_session(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]

    assert (await client.get(f"/v1/review/{doc_id}/audit")).status_code == 401

    container.auth.auth = AuthContext(auth_id="user-2", org_id="org-2", roles=("member",))
    assert (await client.get(f"/v1/review/{doc_id}/audit", headers=COOKIE)).status_code == 404
