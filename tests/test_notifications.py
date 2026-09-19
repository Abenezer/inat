from httpx import Response

from inat.ports import AuthContext
from tests.helpers import pending_review_document, stored_document

ADMIN = AuthContext(auth_id="admin-1", org_id="org-cdt", roles=("admin",))


async def _as_admin(container) -> None:
    container.auth.auth = ADMIN


async def _put_settings(client, *, phone: str) -> Response:
    return await client.put(
        "/v1/settings",
        json={"notificationPhone": phone},
        headers={"Cookie": "session=abc"},
    )


async def _get_settings(client) -> Response:
    return await client.get("/v1/settings", headers={"Cookie": "session=abc"})


async def _process_invoice(client, container) -> Response:
    return await pending_review_document(client, container)


async def test_settings_endpoint_sets_and_reads_notification_phone(client, container) -> None:
    await _as_admin(container)
    put = await _put_settings(client, phone="+TENANT-branch")
    assert put.status_code == 200
    assert put.json()["notificationPhone"] == "+TENANT-branch"

    get = await _get_settings(client)
    assert get.status_code == 200
    assert get.json()["notificationPhone"] == "+TENANT-branch"


async def test_settings_requires_admin(client, container) -> None:
    resp = await _put_settings(client, phone="+1")
    assert resp.status_code == 403


async def test_settings_requires_session(client, container) -> None:
    resp = await client.put("/v1/settings", json={"notificationPhone": "+1"})
    assert resp.status_code == 401


async def test_pending_review_triggers_review_notification(client, container) -> None:
    await _as_admin(container)
    await _put_settings(client, phone="+TENANT-branch")
    resp = await _process_invoice(client, container)

    stored = await stored_document(container, resp)
    assert stored["status"] == "PendingReview"
    actions = [a["action"] for a in stored["audit"]]
    assert "ReviewRequested" in actions

    assert len(container.notifier.messages) == 1
    message = container.notifier.messages[0]
    assert message["org_id"] == "org-cdt"
    assert message["recipient"] == "+TENANT-branch"
    assert "Incoming Invoice" in message["content"]
    assert "Confidence: 95%" in message["content"]
    assert "supplierName: fake-value" in message["content"]
    assert "Summary: fake-llm-response" in message["content"]
    assert message["channels"] == ["TELEGRAM", "EMAIL"]
    assert message["action_url"] == f"http://localhost:8000/review/{stored['_id']}"


async def test_no_channels_does_not_notify(client, container) -> None:
    await _as_admin(container)
    resp = await client.put(
        "/v1/settings",
        json={"notificationPhone": "+TENANT-branch", "notificationChannels": []},
        headers={"Cookie": "session=abc"},
    )
    assert resp.status_code == 200
    await _process_invoice(client, container)

    assert container.notifier.messages == []


async def test_no_notification_phone_does_not_fail_pipeline(client, container) -> None:
    resp = await _process_invoice(client, container)

    stored = await stored_document(container, resp)
    assert stored["status"] == "PendingReview"
    actions = [a["action"] for a in stored["audit"]]
    assert "ReviewRequested" in actions
    assert container.notifier.messages == []


async def test_notifier_failure_does_not_fail_pipeline(config) -> None:
    from httpx import ASGITransport, AsyncClient, ConnectError

    from inat.deps import build_container
    from inat.main import create_app
    from inat.ports import AuthContext as AC
    from tests.fakes import FakeLLM, FakeSessionValidator, FakeStorage

    class _FailingNotifier:
        async def send(self, **kwargs) -> None:
            raise ConnectError("catch down")

    c = build_container(
        config,
        llm=FakeLLM(),
        storage=FakeStorage(),
        notifier=_FailingNotifier(),
        auth=FakeSessionValidator(AC(auth_id="admin", org_id="org-cdt", roles=("admin",))),
    )
    await c.mongo.drop_all()
    app = create_app(config=config, container=c)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await _put_settings(client, phone="+TENANT-branch")
        resp = await _process_invoice(client, c)

    stored = await c.mongo.documents("org-cdt").find_one({"_id": resp.json()["documentId"]})
    assert stored is not None
    assert stored["status"] == "PendingReview"
    assert "ReviewRequested" in [a["action"] for a in stored["audit"]]
    await c.mongo.close()