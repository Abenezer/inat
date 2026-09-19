
from tests.helpers import multipart, submit


def _batch(*names: str) -> list[tuple[str, tuple[str, bytes, str]]]:
    return [
        ("files", (name, f"%PDF-1.4 {name}".encode(), "application/pdf"))
        for name in names
    ]


async def _post_batch(client, files, key: str | None = None):
    form = {"idempotencyKey": key} if key else {}
    return await client.post(
        "/v1/documents", data=form, files=files, headers={"X-Api-Key": "key_test"}
    )


async def test_valid_submission_returns_202_with_received_status(client, container) -> None:
    resp = await submit(client, container)
    assert resp.status_code == 202
    body = resp.json()
    assert body["status"] == "Received"
    assert body["documentId"]
    assert body["docNumber"].startswith("DOC-")

    stored = await container.mongo.documents("org-cdt").find_one(
        {"_id": body["documentId"]}
    )
    assert stored is not None
    assert stored["file_ref"]["bucket"] == "documents"
    assert stored["submitted_by"] == "Test User"

    actions = [a["action"] for a in stored["audit"]]
    assert "DocumentReceived" in actions
    assert "FileStored" in actions


async def test_submission_provisions_tenant_if_absent(client, container) -> None:
    assert await container.mongo.system_db["tenants"].find_one({"org_id": "org-cdt"}) is None
    resp = await submit(client, container)
    assert resp.status_code == 202
    assert await container.mongo.system_db["tenants"].find_one({"org_id": "org-cdt"}) is not None


async def test_missing_credentials_rejected(client, container) -> None:
    form, files = multipart()
    resp = await client.post("/v1/documents", data=form, files=files)
    assert resp.status_code == 401


async def test_unsupported_file_type_rejected(client, container) -> None:
    resp = await submit(
        client, container, content_type="application/zip", filename="archive.zip"
    )
    assert resp.status_code == 415


async def test_oversize_file_rejected(client, container) -> None:
    resp = await submit(
        client, container, data=b"x" * (container.config.max_file_size_bytes + 1)
    )
    assert resp.status_code == 413


async def test_same_idempotency_key_does_not_duplicate(client, container) -> None:
    first = await submit(client, container, key="key-1")
    second = await submit(client, container, key="key-1")
    assert first.status_code == 202 and second.status_code == 202
    assert first.json()["documentId"] == second.json()["documentId"]

    docs = await container.mongo.documents("org-cdt").count_documents({})
    assert docs == 1


async def test_pre_supplied_text_is_stored(client, container) -> None:
    resp = await submit(client, container, text="INVOICE 123 from ACME")
    assert resp.status_code == 202
    stored = await container.mongo.documents("org-cdt").find_one(
        {"_id": resp.json()["documentId"]}
    )
    assert stored["extracted_text"] == "INVOICE 123 from ACME"


async def test_file_is_stored_via_storage(client, container) -> None:
    await submit(client, container, data=b"pdf-bytes")
    stored = container.storage.objects
    assert stored, "storage fake should have recorded an object"
    assert stored[0]["data"] == b"pdf-bytes"


async def test_mislabeled_image_sniffs_real_content_type(client, container) -> None:
    resp = await submit(
        client, container,
        data=b"\x89PNG\r\n\x1a\n fake-png-bytes",
        content_type="application/pdf",
        filename="screenshot.png",
    )
    assert resp.status_code == 202

    stored_obj = container.storage.objects[0]
    assert stored_obj["content_type"] == "image/png"
    doc = await container.mongo.documents("org-cdt").find_one(
        {"_id": resp.json()["documentId"]}
    )
    assert doc["content_type"] == "image/png"


async def test_multiple_files_each_get_their_own_document(client, container) -> None:
    resp = await _post_batch(client, _batch("a.pdf", "b.pdf"), key="batch-1")
    assert resp.status_code == 202

    body = resp.json()
    documents = body["documents"]
    assert len(documents) == 2
    assert len({d["documentId"] for d in documents}) == 2
    assert len({d["docNumber"] for d in documents}) == 2
    assert body["documentId"] == documents[0]["documentId"]

    assert await container.mongo.documents("org-cdt").count_documents({}) == 2
    keys = sorted(
        [d["idempotency_key"] async for d in container.mongo.documents("org-cdt").find({})]
    )
    assert keys == ["batch-1:0", "batch-1:1"]


async def test_batch_idempotency_replays_whole_batch(client, container) -> None:
    first = await _post_batch(client, _batch("a.pdf", "b.pdf"), key="batch-2")
    second = await _post_batch(client, _batch("a.pdf", "b.pdf"), key="batch-2")
    assert first.status_code == 202 and second.status_code == 202
    assert [d["documentId"] for d in first.json()["documents"]] == [
        d["documentId"] for d in second.json()["documents"]
    ]
    assert await container.mongo.documents("org-cdt").count_documents({}) == 2


async def test_batch_rejects_unsupported_file(client, container) -> None:
    files = _batch("a.pdf") + [("files", ("z.zip", b"PK", "application/zip"))]
    resp = await _post_batch(client, files)
    assert resp.status_code == 415
    assert await container.mongo.documents("org-cdt").count_documents({}) == 0


async def test_no_files_rejected(client, container) -> None:
    resp = await _post_batch(client, [])
    assert resp.status_code == 400


async def test_storage_failure_leaves_no_document(config) -> None:
    from httpx import ASGITransport, AsyncClient

    from inat.deps import build_container
    from inat.main import create_app
    from inat.ports import StorageRef
    from inat.storage import StorageError
    from tests.fakes import FakeLLM, FakeNotifier, FakeSessionValidator

    class _FailingStorage:
        async def put_object(
            self, *, org_id: str, object_key: str, data: bytes, content_type: str
        ) -> StorageRef:
            raise StorageError("boom")

        async def get_object(self, *, org_id: str, object_key: str) -> bytes:
            raise NotImplementedError

        async def presign_get(
            self, *, org_id: str, object_key: str, expires_seconds: int = 900
        ) -> str:
            raise NotImplementedError

    c = build_container(
        config,
        llm=FakeLLM(),
        storage=_FailingStorage(),
        notifier=FakeNotifier(),
        auth=FakeSessionValidator(),
    )
    await c.mongo.drop_all()
    app = create_app(config=config, container=c)
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as client:
        form, files = multipart()
        resp = await client.post(
            "/v1/documents",
            data=form,
            files=files,
            headers={"X-Api-Key": "key_test"},
        )
    assert resp.status_code == 500
    docs = await c.mongo.documents("org-cdt").count_documents({})
    assert docs == 0
    await c.mongo.close()