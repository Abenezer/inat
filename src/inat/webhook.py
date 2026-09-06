from typing import Any

from httpx import AsyncClient


class HttpxWebhookClient:
    async def post(self, *, url: str, payload: dict[str, Any], api_key: str) -> None:
        async with AsyncClient(timeout=30) as client:
            response = await client.post(
                url, json=payload, headers={"X-API-Key": api_key}
            )
            response.raise_for_status()
