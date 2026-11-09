from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from inat.dispatch import _efoy_bill_payload
from inat.main import create_app
from inat.ports import AuthContext
from tests.helpers import pending_review_document, stored_document

COOKIE = {"Cookie": "session=abc"}
MEMBER = AuthContext(auth_id="user-1", org_id="org-cdt", roles=("member",), name="Ann Bee")
ADMIN = AuthContext(auth_id="admin-1", org_id="org-cdt", roles=("admin",), name="Ada Admin")
ERP_URL = "http://erp.example/hook"


@pytest.fixture(autouse=True)
def _member(container):
    container.auth.auth = MEMBER


async def _as_admin(container) -> None:
    container.auth.auth = ADMIN


async def _connector(
    client,
    *,
    name: str = "erp",
    url: str = ERP_URL,
    api_key: str = "erp-key",
    enabled: bool = True,
    document_types: tuple[str, ...] = ("incoming_invoice",),
    contract: str = "generic",
) -> dict:
    resp = await client.post(
        "/v1/connectors",
        json={
            "name": name,
            "url": url,
            "apiKey": api_key,
            "enabled": enabled,
            "documentTypes": list(document_types),
            "contract": contract,
        },
        headers=COOKIE,
    )
    assert resp.status_code == 201
    return resp.json()


async def _approve_and_drain(client, container, doc_id: str):
    approved = await client.post(f"/v1/review/{doc_id}/approve", headers=COOKIE)
    assert approved.status_code == 200
    await container.broker.wait_all()
    return approved


async def test_connectors_crud_admin_only(client, container) -> None:
    listed = await client.get("/v1/connectors", headers=COOKIE)
    assert listed.status_code == 403
    created = await client.post(
        "/v1/connectors", json={"name": "erp", "url": ERP_URL}, headers=COOKIE
    )
    assert created.status_code == 403
    assert (await client.get("/v1/connectors")).status_code == 401

    await _as_admin(container)
    connector = await _connector(client)
    assert connector["name"] == "erp"
    assert connector["url"] == ERP_URL
    assert connector["apiKey"] == "****-key"
    assert connector["enabled"] is True
    assert connector["documentTypes"] == ["incoming_invoice"]

    listed = await client.get("/v1/connectors", headers=COOKIE)
    assert [c["name"] for c in listed.json()["connectors"]] == ["erp"]

    updated = await client.put(
        f"/v1/connectors/{connector['id']}",
        json={"enabled": False, "name": "erp-legacy"},
        headers=COOKIE,
    )
    assert updated.status_code == 200
    assert updated.json()["enabled"] is False
    assert updated.json()["name"] == "erp-legacy"
    assert updated.json()["apiKey"] == "****-key"
    retracted = await client.put(
        f"/v1/connectors/{connector['id']}",
        json={"enabled": True, "name": "erp", "contract": "efoy-invoice"},
        headers=COOKIE,
    )
    assert retracted.status_code == 200
    assert retracted.json()["contract"] == "efoy-invoice"

    missing = await client.put(f"/v1/connectors/{uuid4()}", json={"enabled": False}, headers=COOKIE)
    assert missing.status_code == 404

    bad_url = await client.post(
        "/v1/connectors", json={"name": "bad", "url": "ftp://x"}, headers=COOKIE
    )
    assert bad_url.status_code == 422


async def test_approval_fans_out_to_matching_enabled_connectors(client, container) -> None:
    await _as_admin(container)
    await _connector(client)
    await _connector(
        client, name="crm", url="http://crm.example/hook", document_types=("contract",)
    )
    await _connector(client, name="off", url="http://off.example/hook", enabled=False)

    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]
    await _approve_and_drain(client, container, doc_id)

    stored = await stored_document(container, resp)
    assert stored["status"] == "Completed"
    assert [p["url"] for p in container.webhook.posts] == [ERP_URL]
    post = container.webhook.posts[0]
    assert post["api_key"] == "erp-key"
    payload = post["payload"]
    assert payload["documentId"] == doc_id
    assert payload["documentType"] == "incoming_invoice"
    assert payload["metadata"]["supplierName"] == "fake-value"
    assert payload["summary"] == "fake-llm-response"
    assert "INVOICE #2026-001" in payload["extractedText"]
    assert payload["submittedBy"] == "Ada Admin"
    assert payload["orgId"] == "org-cdt"
    assert payload["fileUrl"].startswith("https://storage.example/")
    assert stored["dispatch_results"] == [
        {"connector": "erp", "status": "delivered", "attempts": 1}
    ]
    actions = [a["action"] for a in stored["audit"]]
    assert "DispatchStarted" in actions
    assert "DispatchSucceeded" in actions


async def test_outgoing_invoice_dispatch_includes_line_items(client, container) -> None:
    await _as_admin(container)
    await _connector(client, document_types=("outgoing_invoice",))

    resp = await pending_review_document(client, container, doc_type="outgoing_invoice")
    doc_id = resp.json()["documentId"]
    await _approve_and_drain(client, container, doc_id)

    stored = await stored_document(container, resp)
    assert stored["status"] == "Completed"
    post = container.webhook.posts[0]
    assert post["payload"]["documentType"] == "outgoing_invoice"
    metadata = post["payload"]["metadata"]
    assert metadata["customerName"] == "fake-value"
    assert metadata["customerTin"] == "1111111111"
    assert metadata["amount"] == "1.00"
    assert "lineItems" in metadata
    assert metadata["lineItems"][0]["description"] == "fake-value"
    assert metadata["lineItems"][0]["quantity"] == "1.00"


async def test_failing_target_retried_then_completed(client, container) -> None:
    await _as_admin(container)
    await _connector(client)
    container.webhook.failures[ERP_URL] = 2

    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]
    await _approve_and_drain(client, container, doc_id)

    stored = await stored_document(container, resp)
    assert stored["status"] == "Completed"
    assert len(container.webhook.posts) == 3
    assert stored["dispatch_results"] == [
        {"connector": "erp", "status": "delivered", "attempts": 3}
    ]


async def test_conflict_fails_without_retry(client, container) -> None:
    await _as_admin(container)
    await _connector(client)
    container.webhook.status_failures[ERP_URL] = [409]

    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]
    await _approve_and_drain(client, container, doc_id)

    stored = await stored_document(container, resp)
    assert stored["status"] == "DispatchFailed"
    assert len(container.webhook.posts) == 1
    assert stored["dispatch_results"][0]["status"] == "failed"
    assert stored["dispatch_results"][0]["attempts"] == 1
    assert "409" in stored["dispatch_results"][0]["error"]


async def test_server_error_is_retried(client, container) -> None:
    await _as_admin(container)
    await _connector(client)
    container.webhook.status_failures[ERP_URL] = [502, 502]

    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]
    await _approve_and_drain(client, container, doc_id)

    stored = await stored_document(container, resp)
    assert stored["status"] == "Completed"
    assert len(container.webhook.posts) == 3
    assert stored["dispatch_results"] == [
        {"connector": "erp", "status": "delivered", "attempts": 3}
    ]


async def test_exhausted_retries_fail_dispatch_notify_and_audit(client, container) -> None:
    await _as_admin(container)
    await _connector(client)
    await container.settings.update("org-cdt", "+TENANT-branch")
    container.webhook.failures[ERP_URL] = 99

    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]
    await _approve_and_drain(client, container, doc_id)

    stored = await stored_document(container, resp)
    assert stored["status"] == "DispatchFailed"
    assert len(container.webhook.posts) == 5
    assert stored["dispatch_results"][0]["status"] == "failed"
    assert stored["dispatch_results"][0]["attempts"] == 5
    actions = [a["action"] for a in stored["audit"]]
    assert "DispatchStarted" in actions
    assert "DispatchFailed" in actions
    assert "DispatchSucceeded" not in actions

    assert len(container.notifier.messages) == 2
    message = container.notifier.messages[-1]
    assert message["recipient"] == "+TENANT-branch"
    assert "dispatch failed" in message["content"]


async def test_retry_dispatch_reenters_job(client, container) -> None:
    await _as_admin(container)
    await _connector(client)
    container.webhook.failures[ERP_URL] = 99

    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]
    await _approve_and_drain(client, container, doc_id)
    stored = await stored_document(container, resp)
    assert stored["status"] == "DispatchFailed"

    container.webhook.failures[ERP_URL] = 0
    retried = await client.post(f"/v1/review/{doc_id}/retry-dispatch", headers=COOKIE)
    assert retried.status_code == 200
    assert retried.json() == {"documentId": doc_id, "status": "Dispatching"}
    await container.broker.wait_all()

    stored = await stored_document(container, resp)
    assert stored["status"] == "Completed"


async def test_retry_dispatch_only_from_failed(client, container) -> None:
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]

    assert (
        await client.post(f"/v1/review/{doc_id}/retry-dispatch", headers=COOKIE)
    ).status_code == 409
    assert (await client.post(f"/v1/review/{doc_id}/retry-dispatch")).status_code == 401


async def test_dispatch_success_notifies_phone(client, container) -> None:
    await _as_admin(container)
    await _connector(client)
    await container.settings.update("org-cdt", "+TENANT-branch")

    resp = await pending_review_document(client, container)
    await _approve_and_drain(client, container, resp.json()["documentId"])

    assert len(container.notifier.messages) == 2
    message = container.notifier.messages[-1]
    assert message["recipient"] == "+TENANT-branch"
    assert "dispatched successfully" in message["content"]


async def test_efoy_contract_maps_metadata_to_top_level(client, container) -> None:
    await _as_admin(container)
    created = await client.post(
        "/v1/connectors",
        json={
            "name": "efoy",
            "url": ERP_URL,
            "apiKey": "erp-key",
            "documentTypes": ["outgoing_invoice"],
            "contract": "efoy-invoice",
        },
        headers=COOKIE,
    )
    assert created.status_code == 201
    assert created.json()["contract"] == "efoy-invoice"

    resp = await pending_review_document(client, container, doc_type="outgoing_invoice")
    doc_id = resp.json()["documentId"]
    await _approve_and_drain(client, container, doc_id)

    post = container.webhook.posts[0]
    payload = post["payload"]
    assert payload["customerName"] == "fake-value"
    assert payload["customerTin"] == "1111111111"
    assert payload["invoiceReferenceNumber"] == "fake-value"
    assert payload["referenceDate"] == "2026-01-01"
    assert payload["fileUrl"].startswith("https://storage.example/")
    assert "metadata" not in payload
    line = payload["lineItems"][0]
    assert line["description"] == "fake-value"
    assert line["quantity"] == 1.0
    assert isinstance(line["quantity"], float)
    assert isinstance(line["unitPrice"], float)

    stored = await stored_document(container, resp)
    assert stored["status"] == "Completed"


async def test_efoy_withholding_receivable_contract_maps_receipt_to_intake(
    client, container
) -> None:
    await _as_admin(container)
    created = await client.post(
        "/v1/connectors",
        json={
            "name": "efoy-withholding",
            "url": ERP_URL,
            "apiKey": "erp-key",
            "documentTypes": ["withholding_receivable"],
            "contract": "efoy-withholding-receivable",
        },
        headers=COOKIE,
    )
    assert created.status_code == 201
    assert created.json()["contract"] == "efoy-withholding-receivable"

    resp = await pending_review_document(client, container, doc_type="withholding_receivable")
    doc_id = resp.json()["documentId"]
    await _approve_and_drain(client, container, doc_id)

    post = container.webhook.posts[0]
    payload = post["payload"]
    assert payload["sourceSystem"] == "inat"
    assert payload["sourceDocumentId"] == doc_id
    assert payload["receiptNumber"] == "fake-value"
    assert payload["receiptDate"] == "2026-01-01"
    assert payload["customerName"] == "fake-value"
    assert payload["customerTin"] == "1111111111"
    assert payload["invoiceNumber"] == "fake-value"
    assert payload["grossAmount"] == 1.0
    assert isinstance(payload["grossAmount"], float)
    assert payload["rate"] == 1.0
    assert isinstance(payload["rate"], float)
    assert payload["withheldAmount"] == 1.0
    assert isinstance(payload["withheldAmount"], float)
    assert payload["fileUrl"].startswith("https://storage.example/")
    assert "metadata" not in payload

    stored = await stored_document(container, resp)
    assert stored["status"] == "Completed"


async def test_efoy_bill_contract_maps_incoming_invoice_to_intake(client, container) -> None:
    await _as_admin(container)
    created = await client.post(
        "/v1/connectors",
        json={
            "name": "efoy-expense",
            "url": ERP_URL,
            "apiKey": "erp-key",
            "documentTypes": ["incoming_invoice"],
            "contract": "efoy-bill",
        },
        headers=COOKIE,
    )
    assert created.status_code == 201
    assert created.json()["contract"] == "efoy-bill"

    resp = await pending_review_document(client, container, doc_type="incoming_invoice")
    doc_id = resp.json()["documentId"]
    await _approve_and_drain(client, container, doc_id)

    post = container.webhook.posts[0]
    payload = post["payload"]
    assert payload["sourceDocumentId"] == doc_id
    assert payload["sourceSystem"] == "inat"
    assert payload["vendorName"] == "fake-value"
    assert payload["vendorTin"] == "1111111111"
    assert payload["categoryName"] == "fake-value"
    assert payload["vendorReceiptRef"] == "fake-value"
    assert payload["mrc"] == "fake-value"
    assert payload["billDate"] == "2026-01-01"
    assert payload["totalAmount"] == 1.0
    assert isinstance(payload["totalAmount"], float)
    assert payload["fileUrl"].startswith("https://storage.example/")
    assert "metadata" not in payload
    line = payload["lineItems"][0]
    assert line["description"] == "fake-value"
    assert line["quantity"] == 1.0
    assert isinstance(line["quantity"], float)
    assert isinstance(line["unitPrice"], float)
    assert isinstance(line["vatRate"], float)

    stored = await stored_document(container, resp)
    assert stored["status"] == "Completed"


def test_efoy_bill_payload_omits_absent_category_and_tin() -> None:
    payload = _efoy_bill_payload({"documentId": "doc-1", "metadata": {"supplierName": "ACME"}})

    assert payload["sourceDocumentId"] == "doc-1"
    assert payload["sourceSystem"] == "inat"
    assert payload["vendorName"] == "ACME"
    assert payload["vendorTin"] is None
    assert payload["categoryName"] is None
    assert payload["mrc"] is None
    assert payload["totalAmount"] == 0.0


async def test_approve_without_connectors_completes(client, container) -> None:
    resp = await pending_review_document(client, container)
    await _approve_and_drain(client, container, resp.json()["documentId"])

    stored = await stored_document(container, resp)
    assert stored["status"] == "Completed"
    assert stored["dispatch_results"] == []
    assert container.webhook.posts == []


def _zombie_doc(org_id: str, *, doc_id: str, started_at: str) -> dict:
    return {
        "_id": doc_id,
        "org_id": org_id,
        "doc_number": "DOC-TEST-" + doc_id[:8],
        "status": "Dispatching",
        "document_type": "incoming_invoice",
        "metadata": {},
        "audit": [
            {"action": "Approved", "actor": "user-1", "time": started_at},
            {"action": "DispatchStarted", "actor": "system", "time": started_at},
        ],
    }


async def test_recover_stale_reenqueues_zombie_dispatch(client, container) -> None:
    org_id = "org-cdt"
    stale = _zombie_doc(
        org_id,
        doc_id=str(uuid4()),
        started_at="2026-01-01T00:00:00+00:00",
    )
    fresh = _zombie_doc(
        org_id,
        doc_id=str(uuid4()),
        started_at=datetime.now(UTC).isoformat(),
    )
    await container.mongo.documents(org_id).insert_many([stale, fresh])

    recovered = await container.dispatch.recover_stale()
    await container.broker.wait_all()

    assert UUID(stale["_id"]) in recovered
    assert UUID(fresh["_id"]) not in recovered
    recovered_doc = await container.mongo.documents(org_id).find_one({"_id": stale["_id"]})
    assert recovered_doc["status"] == "Completed"
    fresh_doc = await container.mongo.documents(org_id).find_one({"_id": fresh["_id"]})
    assert fresh_doc["status"] == "Dispatching"


async def test_lifespan_runs_recovery_on_startup(container) -> None:
    org_id = "org-cdt"
    stale = _zombie_doc(
        org_id,
        doc_id=str(uuid4()),
        started_at="2026-01-01T00:00:00+00:00",
    )
    await container.mongo.documents(org_id).insert_one(stale)

    app = create_app(config=container.config, container=container)
    async with app.router.lifespan_context(app):
        await container.broker.wait_all()

    recovered = await container.mongo.documents(org_id).find_one({"_id": stale["_id"]})
    assert recovered["status"] == "Completed"
