from inat.db import Mongo


class OrgCache:
    """Per-org business names synced from truAuth sessions.

    Written whenever a session is validated, read by pipeline workers that only
    know the org id and have no auth context.
    """

    def __init__(self, mongo: Mongo) -> None:
        self._mongo = mongo

    async def record(self, org_id: str, name: str) -> None:
        if not name:
            return
        await self._mongo.system_db["orgs"].update_one(
            {"_id": org_id}, {"$set": {"name": name}}, upsert=True
        )

    async def name(self, org_id: str) -> str:
        data = await self._mongo.system_db["orgs"].find_one({"_id": org_id})
        return str((data or {}).get("name") or "")
