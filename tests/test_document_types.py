import pytest

from inat.domain import SYSTEM_DOCUMENT_TYPES
from inat.ports import AuthContext
from tests.helpers import (
    classify_as,
    pending_review_document,
    stored_document,
    submit,
    text_pdf,
)

COOKIE = {"Cookie": "session=abc"}
MEMBER = AuthContext(auth_id="user-1", org_id="org-cdt", roles=("member",))
ADMIN = AuthContext(auth_id="admin-1", org_id="org-cdt", roles=("admin",))

DELIVERY_NOTE = {
    "name": "Delivery Note",
    "code": "delivery_note",
    "fields": [{"field": "supplierName", "type": "string", "label": "Supplier", "required": True}],
}


@pytest.fixture(autouse=True)
def _member(container):
    container.auth.auth = MEMBER


async def _as_admin(container) -> None:
    container.auth.auth = ADMIN


async def _submit_note(client, container):
    resp = await submit(
        client,
        container,
        data=text_pdf("DELIVERY NOTE #42 from ACME Corp"),
        content_type="application/pdf",
        filename="note.pdf",
    )
    assert resp.status_code == 202
    await container.broker.wait_all()
    return resp


async def test_admin_lists_system_types(client, container) -> None:
    await _as_admin(container)

    resp = await client.get("/v1/document-types", headers=COOKIE)

    assert resp.status_code == 200
    types = resp.json()["documentTypes"]
    assert len(types) == len(SYSTEM_DOCUMENT_TYPES)
    invoice = next(t for t in types if t["code"] == "incoming_invoice")
    assert invoice["name"] == "Incoming Invoice"
    assert invoice["isSystem"] is True
    assert {f["field"] for f in invoice["fields"]} == {
        "supplierName",
        "supplierTin",
        "invoiceNumber",
        "mrc",
        "date",
        "amount",
        "category",
        "lineItems",
    }


async def test_members_cannot_reach_document_types(client) -> None:
    assert (await client.get("/v1/document-types", headers=COOKIE)).status_code == 403
    assert (
        await client.post("/v1/document-types", json=DELIVERY_NOTE, headers=COOKIE)
    ).status_code == 403
    assert (await client.get("/v1/document-types")).status_code == 401


async def test_admin_creates_custom_type(client, container) -> None:
    await _as_admin(container)

    resp = await client.post("/v1/document-types", json=DELIVERY_NOTE, headers=COOKIE)

    assert resp.status_code == 201
    body = resp.json()
    assert body["code"] == "delivery_note"
    assert body["name"] == "Delivery Note"
    assert body["isSystem"] is False
    assert body["fields"][0]["field"] == "supplierName"

    listed = await client.get("/v1/document-types", headers=COOKIE)
    assert len(listed.json()["documentTypes"]) == len(SYSTEM_DOCUMENT_TYPES) + 1


async def test_custom_type_field_description_and_pattern_round_trip(client, container) -> None:
    await _as_admin(container)

    created = await client.post(
        "/v1/document-types",
        json={
            "name": "TIN Note",
            "code": "tin_note",
            "fields": [
                {
                    "field": "tin",
                    "type": "string",
                    "label": "TIN",
                    "description": "exactly 10 digits",
                    "hint": "10 digits, no spaces.",
                    "pattern": r"^\d{10}$",
                }
            ],
        },
        headers=COOKIE,
    )

    assert created.status_code == 201
    field = created.json()["fields"][0]
    assert field["description"] == "exactly 10 digits"
    assert field["hint"] == "10 digits, no spaces."
    assert field["pattern"] == r"^\d{10}$"

    listed = await client.get("/v1/document-types", headers=COOKIE)
    field = next(t for t in listed.json()["documentTypes"] if t["code"] == "tin_note")["fields"][0]
    assert field["description"] == "exactly 10 digits"
    assert field["hint"] == "10 digits, no spaces."
    assert field["pattern"] == r"^\d{10}$"


async def test_duplicate_code_rejected(client, container) -> None:
    await _as_admin(container)
    first = await client.post("/v1/document-types", json=DELIVERY_NOTE, headers=COOKIE)
    assert first.status_code == 201

    second = await client.post("/v1/document-types", json=DELIVERY_NOTE, headers=COOKIE)

    assert second.status_code == 409


async def test_invalid_schema_rejected(client, container) -> None:
    await _as_admin(container)

    bad_type = await client.post(
        "/v1/document-types",
        json={
            **DELIVERY_NOTE,
            "code": "bad",
            "fields": [{"field": "x", "type": "nonsense", "label": "X"}],
        },
        headers=COOKIE,
    )
    assert bad_type.status_code == 422

    no_fields = await client.post(
        "/v1/document-types",
        json={**DELIVERY_NOTE, "code": "empty", "fields": []},
        headers=COOKIE,
    )
    assert no_fields.status_code == 422


async def test_custom_type_becomes_classification_candidate_and_review_choice(
    client, container
) -> None:
    await _as_admin(container)
    created = await client.post("/v1/document-types", json=DELIVERY_NOTE, headers=COOKIE)
    assert created.status_code == 201

    classify_as(container, doc_type="delivery_note", confidence=0.9)
    resp = await _submit_note(client, container)
    stored = await stored_document(container, resp)
    assert stored["status"] == "PendingReview"
    assert stored["document_type"] == "delivery_note"
    assert set(stored["metadata"]) == {"supplierName"}

    classify_as(container, doc_type="incoming_invoice")
    resp = await pending_review_document(client, container)
    changed = await client.post(
        f"/v1/review/{resp.json()['documentId']}/change-type",
        json={"documentType": "delivery_note"},
        headers=COOKIE,
    )
    assert changed.status_code == 200
    stored = await stored_document(container, resp)
    assert stored["document_type"] == "delivery_note"
    assert set(stored["metadata"]) == {"supplierName"}


async def test_unknown_settings_keys_are_ignored(client, container) -> None:
    await _as_admin(container)

    resp = await client.put(
        "/v1/settings",
        json={"notificationPhone": "+TENANT-branch", "storageConfig": {"bucket": "evil"}},
        headers=COOKIE,
    )

    assert resp.status_code == 200
    assert resp.json()["notificationPhone"] == "+TENANT-branch"
    raw = await container.mongo.tenant_db("org-cdt")["settings"].find_one({"_id": "tenant"})
    assert raw is not None
    assert "storageConfig" not in raw
    assert "storage_config" not in raw


async def test_system_types_carry_descriptions(client, container) -> None:
    await _as_admin(container)

    listed = await client.get("/v1/document-types", headers=COOKIE)

    types = {t["code"]: t for t in listed.json()["documentTypes"]}
    assert "must pay" in types["incoming_invoice"]["description"]
    assert "owes us" in types["outgoing_invoice"]["description"]
    assert all("description" in t for t in types.values())


async def test_system_types_carry_short_user_facing_hints(client, container) -> None:
    await _as_admin(container)

    listed = await client.get("/v1/document-types", headers=COOKIE)

    for doc_type in listed.json()["documentTypes"]:
        if not doc_type["isSystem"]:
            continue
        for field in doc_type["fields"]:
            hint = field["hint"]
            assert hint, f"{doc_type['code']}.{field['field']} has no hint"
            assert len(hint) <= 100, f"{doc_type['code']}.{field['field']} hint is too long"
            assert "Business context" not in hint
            assert "verbatim" not in hint


async def test_creates_type_with_description(client, container) -> None:
    await _as_admin(container)

    created = await client.post(
        "/v1/document-types",
        json={
            **DELIVERY_NOTE,
            "description": "A note that my goods have been delivered.",
        },
        headers=COOKIE,
    )

    assert created.status_code == 201
    assert created.json()["description"] == "A note that my goods have been delivered."


async def test_create_rejects_over_cap_description(client, container) -> None:
    await _as_admin(container)

    resp = await client.post(
        "/v1/document-types",
        json={**DELIVERY_NOTE, "description": "x" * 1001},
        headers=COOKIE,
    )

    assert resp.status_code == 422


async def test_create_without_description_defaults_empty(client, container) -> None:
    await _as_admin(container)

    created = await client.post("/v1/document-types", json=DELIVERY_NOTE, headers=COOKIE)

    assert created.status_code == 201
    assert created.json()["description"] == ""
