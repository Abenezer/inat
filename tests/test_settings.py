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
    assert body["businessContext"] == body["businessContextTemplate"]
    assert "Customers" in body["businessContextTemplate"]
    assert "Vendors" in body["businessContextTemplate"]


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
