import pytest
from httpx import Response

from inat.ports import AuthContext

BUSINESS_CONTEXT_MAX = 4000
KEYS = {"X-Api-Key": "key_test"}
ADMIN = AuthContext(auth_id="admin-1", org_id="org-cdt", roles=("admin",))
MEMBER = AuthContext(auth_id="member-1", org_id="org-cdt", roles=("member",))


def _as_admin(container) -> None:
    container.auth.auth = ADMIN


@pytest.fixture(autouse=True)
def _admin(container) -> None:
    _as_admin(container)


async def get_settings(client) -> Response:
    return await client.get("/v1/settings", headers=KEYS)


async def test_get_settings_returns_template_when_unset(client) -> None:
    resp = await get_settings(client)

    assert resp.status_code == 200
    body = resp.json()
    assert body["notificationPhone"] == ""
    assert body["notificationChannels"] == ["TELEGRAM", "EMAIL"]
    assert body["businessContext"] == body["businessContextTemplate"]
    assert "Customers" in body["businessContextTemplate"]
    assert "Vendors" in body["businessContextTemplate"]


async def test_put_stores_notification_channels(client) -> None:
    resp = await client.put(
        "/v1/settings",
        json={
            "notificationPhone": "+251911111111",
            "notificationChannels": ["EMAIL", "SMS"],
        },
        headers=KEYS,
    )
    assert resp.status_code == 200
    assert resp.json()["notificationChannels"] == ["EMAIL", "SMS"]
    assert (await get_settings(client)).json()["notificationChannels"] == ["EMAIL", "SMS"]


async def test_put_empty_channels_means_messaging_off(client) -> None:
    resp = await client.put(
        "/v1/settings",
        json={"notificationPhone": "+251911111111", "notificationChannels": []},
        headers=KEYS,
    )
    assert resp.status_code == 200
    assert resp.json()["notificationChannels"] == []


async def test_put_omitted_channels_keeps_default(client) -> None:
    await client.put(
        "/v1/settings",
        json={"notificationPhone": "+251911111111", "notificationChannels": ["SMS"]},
        headers=KEYS,
    )
    resp = await client.put(
        "/v1/settings",
        json={"notificationPhone": "+251911111111"},
        headers=KEYS,
    )
    assert resp.status_code == 200
    assert resp.json()["notificationChannels"] == ["SMS"]


async def test_put_rejects_unknown_channel(client) -> None:
    resp = await client.put(
        "/v1/settings",
        json={"notificationPhone": "+251911111111", "notificationChannels": ["WHATSAPP"]},
        headers=KEYS,
    )
    assert resp.status_code == 422


async def test_put_stores_and_returns_business_context(client, container) -> None:
    resp = await client.put(
        "/v1/settings",
        json={"notificationPhone": "+251911111111", "businessContext": "Vendors: DMS."},
        headers=KEYS,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["businessContext"] == "Vendors: DMS."
    assert body["businessContextTemplate"] != body["businessContext"]

    again = await get_settings(client)
    assert again.json()["businessContext"] == "Vendors: DMS."


async def test_put_empty_business_context_stores_it_absent(client, container) -> None:
    await client.put(
        "/v1/settings",
        json={"notificationPhone": "+251911111111", "businessContext": "Vendors: DMS."},
        headers=KEYS,
    )
    resp = await client.put(
        "/v1/settings",
        json={"notificationPhone": "+251911111111", "businessContext": "  "},
        headers=KEYS,
    )
    assert resp.status_code == 200
    stored = await container.mongo.tenant_db("org-cdt")["settings"].find_one({"_id": "tenant"})
    assert "businessContext" not in (stored or {})


async def test_put_rejects_over_cap_business_context(client, container) -> None:
    resp = await client.put(
        "/v1/settings",
        json={
            "notificationPhone": "+251911111111",
            "businessContext": "x" * (BUSINESS_CONTEXT_MAX + 1),
        },
        headers=KEYS,
    )
    assert resp.status_code == 422


async def test_put_accepts_cap_sized_business_context(client, container) -> None:
    resp = await client.put(
        "/v1/settings",
        json={
            "notificationPhone": "+251911111111",
            "businessContext": "x" * BUSINESS_CONTEXT_MAX,
        },
        headers=KEYS,
    )
    assert resp.status_code == 200


async def test_settings_require_admin(client, container) -> None:
    container.auth.auth = MEMBER
    resp = await get_settings(client)
    assert resp.status_code == 403


async def test_put_without_context_field_keeps_stored_context(client, container) -> None:
    await client.put(
        "/v1/settings",
        json={"notificationPhone": "+251911111111", "businessContext": "Vendors: DMS."},
        headers=KEYS,
    )
    resp = await client.put(
        "/v1/settings",
        json={"notificationPhone": "+251912222222"},
        headers=KEYS,
    )
    assert resp.status_code == 200
    assert resp.json()["businessContext"] == "Vendors: DMS."


def _storage_payload(**overrides) -> dict:
    payload = {
        "enabled": True,
        "config": {
            "bucket": "tenant-bucket",
            "endpoint": "localhost:9000",
            "accessKey": "AKIAEXAMPLE",
            "secretKey": "supersecret",
            "secure": False,
            "pathStyle": True,
        },
    }
    payload.update(overrides)
    return payload


async def test_get_reports_storage_disabled_by_default(client) -> None:
    body = (await get_settings(client)).json()
    assert body["storage"]["enabled"] is False
    assert body["storage"]["accessKey"] == ""
    assert body["storage"]["secretKey"] == ""


async def test_put_enables_storage_config_and_masks_secrets(
    client, container, storage_checker
) -> None:
    resp = await client.put(
        "/v1/settings",
        json={"notificationPhone": "+251911111111", "storage": _storage_payload()},
        headers=KEYS,
    )
    assert resp.status_code == 200
    storage = resp.json()["storage"]
    assert storage["enabled"] is True
    assert storage["bucket"] == "tenant-bucket"
    assert storage["endpoint"] == "localhost:9000"
    assert storage["accessKey"] == "****MPLE"
    assert storage["secretKey"] == "****cret"

    raw = await container.mongo.tenant_db("org-cdt")["settings"].find_one({"_id": "tenant"})
    config = raw["storage_config"]
    assert config["bucket"] == "tenant-bucket"
    assert config["access_key"] == "AKIAEXAMPLE"
    assert config["secret_key"] == "supersecret"
    assert config["path_style"] is True
    assert len(storage_checker.checked) == 1
    assert storage_checker.checked[0].endpoint == "localhost:9000"


async def test_put_omitted_secrets_keep_stored_credentials(
    client, container, storage_checker
) -> None:
    await client.put(
        "/v1/settings",
        json={"notificationPhone": "+251911111111", "storage": _storage_payload()},
        headers=KEYS,
    )
    payload = _storage_payload()
    payload["config"]["accessKey"] = ""
    payload["config"]["secretKey"] = ""
    resp = await client.put(
        "/v1/settings",
        json={"notificationPhone": "+251911111111", "storage": payload},
        headers=KEYS,
    )
    assert resp.status_code == 200
    assert storage_checker.checked[-1].access_key == "AKIAEXAMPLE"
    assert storage_checker.checked[-1].secret_key == "supersecret"


async def test_put_disabling_storage_removes_config(client, container) -> None:
    await client.put(
        "/v1/settings",
        json={"notificationPhone": "+251911111111", "storage": _storage_payload()},
        headers=KEYS,
    )
    resp = await client.put(
        "/v1/settings",
        json={
            "notificationPhone": "+251911111111",
            "storage": {"enabled": False},
        },
        headers=KEYS,
    )
    assert resp.status_code == 200
    assert resp.json()["storage"]["enabled"] is False
    raw = await container.mongo.tenant_db("org-cdt")["settings"].find_one({"_id": "tenant"})
    assert "storage_config" not in raw


async def test_put_rejects_unreachable_storage(client, container, storage_checker) -> None:
    storage_checker.error = RuntimeError("connection refused")
    resp = await client.put(
        "/v1/settings",
        json={"notificationPhone": "+251911111111", "storage": _storage_payload()},
        headers=KEYS,
    )
    assert resp.status_code == 422
    assert "connection refused" in resp.json()["detail"]
    raw = await container.mongo.tenant_db("org-cdt")["settings"].find_one({"_id": "tenant"})
    assert "storage_config" not in (raw or {})


async def test_put_rejects_enabling_storage_without_secrets(client, container) -> None:
    payload = _storage_payload()
    payload["config"]["accessKey"] = ""
    payload["config"]["secretKey"] = ""
    resp = await client.put(
        "/v1/settings",
        json={"notificationPhone": "+251911111111", "storage": payload},
        headers=KEYS,
    )
    assert resp.status_code == 422


async def test_put_without_storage_field_keeps_stored_config(client, container) -> None:
    await client.put(
        "/v1/settings",
        json={"notificationPhone": "+251911111111", "storage": _storage_payload()},
        headers=KEYS,
    )
    resp = await client.put(
        "/v1/settings",
        json={"notificationPhone": "+251912222222"},
        headers=KEYS,
    )
    assert resp.status_code == 200
    assert resp.json()["storage"]["enabled"] is True
    assert resp.json()["storage"]["bucket"] == "tenant-bucket"
