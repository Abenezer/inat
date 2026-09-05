
from inat.db import Mongo


class SettingsService:
    def __init__(self, *, mongo: Mongo) -> None:
        self._mongo = mongo

    async def get(self, org_id: str) -> dict[str, str]:
        data = await self._mongo.tenant_db(org_id)["settings"].find_one({"_id": "tenant"})
        return {"notificationPhone": (data or {}).get("notificationPhone", "")}

    async def update(self, org_id: str, notification_phone: str) -> dict[str, str]:
        await self._mongo.tenant_db(org_id)["settings"].update_one(
            {"_id": "tenant"},
            {"$set": {"notificationPhone": notification_phone}},
            upsert=True,
        )
        return {"notificationPhone": notification_phone}