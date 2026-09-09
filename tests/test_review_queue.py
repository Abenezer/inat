from inat.ports import AuthContext
from tests.helpers import pending_review_document

COOKIE = {"Cookie": "session=abc"}
MEMBER = AuthContext(auth_id="user-1", org_id="org-cdt", roles=("member",), name="Ann Bee")


async def test_queue_lists_pending_review_documents(client, container) -> None:
    container.auth.auth = MEMBER
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]

    listing = await client.get("/v1/documents?status=PendingReview", headers=COOKIE)

    assert listing.status_code == 200
    docs = listing.json()["documents"]
    assert [d["documentId"] for d in docs] == [doc_id]
    entry = docs[0]
    assert entry["docNumber"].startswith("DOC-")
    assert entry["status"] == "PendingReview"
    assert entry["documentType"] == "incoming_invoice"
    assert entry["metadata"]["supplierName"] == "fake-value"
    assert entry["summary"] == "fake-llm-response"
    assert entry["confidence"] == 0.95
    assert entry["submittedBy"] == "Ann Bee"
    assert entry["createdAt"]


async def test_queue_filters_by_status(client, container) -> None:
    container.auth.auth = MEMBER
    resp = await pending_review_document(client, container)
    doc_id = resp.json()["documentId"]

    listing = await client.get("/v1/documents?status=Approved", headers=COOKIE)

    assert listing.status_code == 200
    assert listing.json()["documents"] == []

    await client.post(f"/v1/review/{doc_id}/approve", headers=COOKIE)
    listing = await client.get("/v1/documents?status=PendingReview", headers=COOKIE)
    assert listing.json()["documents"] == []


async def test_queue_requires_session(client) -> None:
    assert (await client.get("/v1/documents?status=PendingReview")).status_code == 401


async def test_queue_isolated_by_org(client, container) -> None:
    container.auth.auth = MEMBER
    await pending_review_document(client, container)

    container.auth.auth = AuthContext(auth_id="user-2", org_id="org-2", roles=("member",))
    listing = await client.get("/v1/documents?status=PendingReview", headers=COOKIE)

    assert listing.status_code == 200
    assert listing.json()["documents"] == []
