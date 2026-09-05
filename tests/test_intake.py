from httpx import Response


def _multipart(*, org_id="org-cdt", phone="+15550001", key=None, text=None, filename="inv.pdf",
               content_type="application/pdf", data=b"%PDF-1.4 fake"):
    form = {"orgId": org_id, "phoneNumber": phone}
    if key is not None:
        form["idempotencyKey"] = key
    if text is not None:
        form["text"] = text
    files = {"file": (filename, data, content_type)}
    return form, files


async def _submit(client, container, **overrides) -> Response:
    form, files = _multipart(**overrides)
    return await client.post(
        "/v1/documents",
        data=form,
        files=files,
        headers={"X-Service-Key": container.config.service_api_key},
    )


async def test_valid_submission_returns_202_with_received_status(client, container) -> None:
    resp = await _submit(client, container)
    assert resp.status_code == 202
    await container.broker.wait_all()
    body = resp.json()
    assert body["status"] == "Received"
    assert body["documentId"]
    assert body["docNumber"].startswith("DOC-")

    stored = await container.mongo.tenant_db("org-cdt")["documents"].find_one(
        {"_id": body["documentId"]}
    )
    assert stored is not None
    assert stored["status"] == "Received"
    assert stored["file_ref"]["bucket"] == "documents"
    assert stored["submitted_by"] == "+15550001"

    actions = [a["action"] for a in stored["audit"]]
    assert "DocumentReceived" in actions
    assert "FileStored" in actions


async def test_submission_provisions_tenant_if_absent(client, container) -> None:
    assert await container.mongo.system_db["tenants"].find_one({"org_id": "org-cdt"}) is None
    resp = await _submit(client, container)
    assert resp.status_code == 202
    assert await container.mongo.system_db["tenants"].find_one({"org_id": "org-cdt"}) is not None


async def test_missing_org_id_or_phone_number_rejected(client, container) -> None:
    for missing in ("orgId", "phoneNumber"):
        form, files = _multipart()
        form.pop(missing)
        resp = await client.post(
            "/v1/documents",
            data=form,
            files=files,
            headers={"X-Service-Key": container.config.service_api_key},
        )
        assert resp.status_code == 422


async def test_unsupported_file_type_rejected(client, container) -> None:
    resp = await _submit(
        client, container, content_type="application/zip", filename="archive.zip"
    )
    assert resp.status_code == 415


async def test_oversize_file_rejected(client, container) -> None:
    resp = await _submit(
        client, container, data=b"x" * (container.config.max_file_size_bytes + 1)
    )
    assert resp.status_code == 413


async def test_missing_service_key_rejected(client, container) -> None:
    form, files = _multipart()
    resp = await client.post("/v1/documents", data=form, files=files)
    assert resp.status_code == 401


async def test_same_idempotency_key_does_not_duplicate(client, container) -> None:
    first = await _submit(client, container, key="key-1")
    second = await _submit(client, container, key="key-1")
    assert first.status_code == 202 and second.status_code == 202
    assert first.json()["documentId"] == second.json()["documentId"]

    docs = await container.mongo.tenant_db("org-cdt")["documents"].count_documents({})
    assert docs == 1


async def test_pre_supplied_text_is_stored(client, container) -> None:
    resp = await _submit(client, container, text="INVOICE 123 from ACME")
    assert resp.status_code == 202
    stored = await container.mongo.tenant_db("org-cdt")["documents"].find_one(
        {"_id": resp.json()["documentId"]}
    )
    assert stored["extracted_text"] == "INVOICE 123 from ACME"


async def test_file_is_stored_via_storage(client, container) -> None:
    await _submit(client, container, data=b"pdf-bytes")
    stored = container.storage.objects
    assert stored, "storage fake should have recorded an object"
    assert stored[0]["data"] == b"pdf-bytes"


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
        form, files = _multipart()
        resp = await client.post(
            "/v1/documents",
            data=form,
            files=files,
            headers={"X-Service-Key": c.config.service_api_key},
        )
    assert resp.status_code == 500
    docs = await c.mongo.tenant_db("org-cdt")["documents"].count_documents({})
    assert docs == 0
    await c.mongo.close()
