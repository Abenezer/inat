from motor.motor_asyncio import AsyncIOMotorClient


class Mongo:
    def __init__(self, uri: str, db_name: str) -> None:
        self.client: AsyncIOMotorClient = AsyncIOMotorClient(uri)
        self.db = self.client[db_name]

    async def ping(self) -> bool:
        result = await self.db.command("ping")
        return result.get("ok") == 1.0

    async def close(self) -> None:
        self.client.close()