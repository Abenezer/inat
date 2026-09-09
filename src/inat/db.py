from motor.motor_asyncio import (
    AsyncIOMotorClient,
    AsyncIOMotorCollection,
    AsyncIOMotorDatabase,
)


def tenant_db_name(org_id: str) -> str:
    return f"tenant_{org_id}"


class Mongo:
    def __init__(self, uri: str, system_db_name: str) -> None:
        self.client: AsyncIOMotorClient = AsyncIOMotorClient(uri)
        self.system_db_name = system_db_name

    @property
    def system_db(self) -> AsyncIOMotorDatabase:
        return self.client[self.system_db_name]

    def tenant_db(self, org_id: str) -> AsyncIOMotorDatabase:
        return self.client[tenant_db_name(org_id)]

    def documents(self, org_id: str) -> AsyncIOMotorCollection:
        return self.tenant_db(org_id)["documents"]

    async def tenant_org_ids(self) -> list[str]:
        prefix = tenant_db_name("")
        names = await self.client.list_database_names()
        return [name[len(prefix):] for name in names if name.startswith(prefix)]

    async def ping(self) -> bool:
        result = await self.system_db.command("ping")
        return result.get("ok") == 1.0

    async def drop_all(self) -> None:
        await self.client.drop_database(self.system_db_name)
        names = await self.client.list_database_names()
        for name in names:
            if name.startswith("tenant_"):
                await self.client.drop_database(name)

    async def close(self) -> None:
        self.client.close()