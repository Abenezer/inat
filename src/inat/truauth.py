import logging
from datetime import UTC, datetime
from typing import Any

from httpx import AsyncBaseTransport, AsyncClient, HTTPError

from inat.db import Mongo
from inat.orgs import OrgCache
from inat.ports import AuthContext

logger = logging.getLogger(__name__)


class TruAuthSessionValidator:
    def __init__(
        self,
        mongo: Mongo,
        *,
        base_url: str,
        transport: AsyncBaseTransport | None = None,
    ) -> None:
        self._mongo = mongo
        self._base_url = base_url.rstrip("/")
        self._transport = transport

    async def validate(
        self, *, cookie: str | None = None, api_key: str | None = None
    ) -> AuthContext | None:
        if not cookie and not api_key:
            return None
        try:
            async with AsyncClient(
                base_url=self._base_url, transport=self._transport, timeout=10.0
            ) as client:
                headers = {}
                if api_key:
                    headers["X-Api-Key"] = api_key
                elif cookie:
                    headers["Cookie"] = cookie
                else:
                    return None
                response = await client.get("/api/auth/get-session", headers=headers)
        except HTTPError as exc:
            logger.warning("truAuth session validation failed: %s", exc)
            return None
        if response.status_code != 200:
            return None
        try:
            body = response.json()
        except ValueError:
            return None
        if not isinstance(body, dict):
            return None
        user = body.get("user")
        if not isinstance(user, dict):
            return None
        auth_id = user.get("id")
        org_id = user.get("orgId")
        if not auth_id or not org_id:
            return None
        roles = tuple(str(role) for role in (user.get("roles") or []))
        name = str(user.get("name") or "")
        email = str(user.get("email") or "")
        await self._sync(str(auth_id), user, str(org_id), roles)
        return AuthContext(
            auth_id=str(auth_id),
            org_id=str(org_id),
            roles=roles,
            name=name,
            email=email,
        )

    async def _sync(
        self, auth_id: str, user: dict[str, Any], org_id: str, roles: tuple[str, ...]
    ) -> None:
        await self._mongo.system_db["users"].update_one(
            {"auth_id": auth_id},
            {
                "$set": {
                    "email": user.get("email", ""),
                    "name": user.get("name", ""),
                    "org_id": org_id,
                    "roles": list(roles),
                    "synced_at": datetime.now(UTC).isoformat(),
                }
            },
            upsert=True,
        )
        await OrgCache(self._mongo).record(org_id, str(user.get("orgName") or ""))
