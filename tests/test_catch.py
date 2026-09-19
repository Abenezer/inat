import json

import httpx

from inat.catch import CatchNotifier


def _notifier(captured: dict) -> CatchNotifier:
    def handler(request: httpx.Request) -> httpx.Response:
        captured["headers"] = dict(request.headers)
        captured["payload"] = json.loads(request.content.decode())
        captured["url"] = str(request.url)
        return httpx.Response(200, json={"id": "msg-1", "status": "queued"})

    return CatchNotifier(
        base_url="http://catch.test", api_key="secret", transport=httpx.MockTransport(handler)
    )


async def test_send_phone_recipient_with_review_action() -> None:
    captured: dict = {}

    await _notifier(captured).send(
        org_id="org-1",
        recipient="+251911222333",
        content="New document awaiting review",
        action_url="https://inat.truwrk.lo/review/doc-1",
        channels=["TELEGRAM", "EMAIL"],
    )

    assert captured["url"] == "http://catch.test/messages"
    assert captured["headers"]["x-api-key"] == "secret"
    assert captured["payload"]["organizationId"] == "org-1"
    assert captured["payload"]["sender"] == {"type": "system", "address": "in@"}
    assert captured["payload"]["recipient"] == {"phone": "+251911222333"}
    assert captured["payload"]["content"] == "New document awaiting review"
    assert captured["payload"]["channels"] == ["TELEGRAM", "EMAIL"]
    assert captured["payload"]["actions"] == [
        {"text": "Review", "url": "https://inat.truwrk.lo/review/doc-1"}
    ]


async def test_send_catch_id_recipient_without_action() -> None:
    captured: dict = {}

    await _notifier(captured).send(
        org_id="org-1", recipient="+TENANT-branch", content="dispatched successfully"
    )

    assert captured["payload"]["recipient"] == {"catchId": "+TENANT-branch"}
    assert "actions" not in captured["payload"]
    assert "channels" not in captured["payload"]
