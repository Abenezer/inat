from typing import Any

import httpx

from inat.truauth import TruAuthSessionValidator

SESSION: dict[str, Any] = {
    "user": {
        "id": "auth-1",
        "email": "ann@example.com",
        "name": "Ann Bee",
        "roles": ["owner", "admin"],
        "orgId": "org-1",
        "orgName": "Example Business PLC",
    },
    "session": {"id": "session-1"},
}

SESSION_WITHOUT_BUSINESS_NAME: dict[str, Any] = {
    "user": {k: v for k, v in SESSION["user"].items() if k != "orgName"},
    "session": {},
}


def _validator(container, *, payload=SESSION, status_code: int = 200):
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["cookie"] = request.headers.get("cookie", "")
        seen["api_key"] = request.headers.get("x-api-key", "")
        seen["url"] = str(request.url)
        return httpx.Response(status_code, json=payload)

    validator = TruAuthSessionValidator(
        container.mongo,
        base_url="http://truauth.test",
        transport=httpx.MockTransport(handler),
    )
    return validator, seen


async def test_valid_session_returns_context_syncs_user_and_forwards_cookie(
    container,
) -> None:
    validator, seen = _validator(container)

    auth = await validator.validate(cookie="truwrk_session=abc123")

    assert auth is not None
    assert auth.auth_id == "auth-1"
    assert auth.org_id == "org-1"
    assert auth.roles == ("owner", "admin")
    assert auth.name == "Ann Bee"
    assert auth.email == "ann@example.com"
    assert seen["cookie"] == "truwrk_session=abc123"
    assert seen["url"] == "http://truauth.test/api/auth/get-session"
    user = await container.mongo.system_db["users"].find_one({"auth_id": "auth-1"})
    assert user is not None
    assert user["email"] == "ann@example.com"
    assert user["org_id"] == "org-1"
    assert user["roles"] == ["owner", "admin"]


async def test_api_key_auth_forwards_x_api_key_header(container) -> None:
    validator, seen = _validator(container)

    auth = await validator.validate(api_key="key_abc123")

    assert auth is not None
    assert auth.org_id == "org-1"
    assert seen["api_key"] == "key_abc123"
    assert seen["cookie"] == ""


async def test_no_credential_returns_none(container) -> None:
    validator, _ = _validator(container)
    assert await validator.validate() is None


async def test_sync_updates_changed_roles(container) -> None:
    validator, _ = _validator(container)
    assert await validator.validate(cookie="truwrk_session=abc") is not None

    member_session = {"user": {**SESSION["user"], "roles": ["member"]}, "session": {}}
    validator, _ = _validator(container, payload=member_session)
    auth = await validator.validate(cookie="truwrk_session=abc")

    assert auth is not None
    assert auth.roles == ("member",)
    user = await container.mongo.system_db["users"].find_one({"auth_id": "auth-1"})
    assert user is not None
    assert user["roles"] == ["member"]


async def test_null_body_means_no_session(container) -> None:
    validator, _ = _validator(container, payload=None)

    assert await validator.validate(cookie="truwrk_session=stale") is None
    assert await container.mongo.system_db["users"].find_one({"auth_id": "auth-1"}) is None


async def test_missing_org_means_no_session(container) -> None:
    no_org = {"user": {**SESSION["user"], "orgId": None}, "session": {}}
    validator, _ = _validator(container, payload=no_org)

    assert await validator.validate(cookie="truwrk_session=abc") is None


async def test_error_status_means_no_session(container) -> None:
    validator, _ = _validator(container, payload={"error": "x"}, status_code=401)

    assert await validator.validate(cookie="truwrk_session=abc") is None


async def test_session_caches_business_name(container) -> None:
    validator, _ = _validator(container)

    await validator.validate(cookie="truwrk_session=abc")

    org = await container.mongo.system_db["orgs"].find_one({"_id": "org-1"})
    assert org is not None
    assert org["name"] == "Example Business PLC"


async def test_changed_business_name_self_heals(container) -> None:
    validator, _ = _validator(container)
    await validator.validate(cookie="truwrk_session=abc")

    renamed = {"user": {**SESSION["user"], "orgName": "Example Business Ltd"}, "session": {}}
    validator, _ = _validator(container, payload=renamed)
    await validator.validate(cookie="truwrk_session=abc")

    org = await container.mongo.system_db["orgs"].find_one({"_id": "org-1"})
    assert org is not None
    assert org["name"] == "Example Business Ltd"


async def test_session_without_business_name_leaves_cache_untouched(container) -> None:
    validator, _ = _validator(container, payload=SESSION_WITHOUT_BUSINESS_NAME)

    await validator.validate(cookie="truwrk_session=abc")

    org = await container.mongo.system_db["orgs"].find_one({"_id": "org-1"})
    assert org is None
