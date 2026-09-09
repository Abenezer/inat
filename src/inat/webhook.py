from typing import Any

from httpx import AsyncClient, HTTPStatusError


class HttpxWebhookClient:
    async def post(self, *, url: str, payload: dict[str, Any], api_key: str) -> None:
        async with AsyncClient(timeout=30) as client:
            response = await client.post(
                url, json=payload, headers={"X-API-Key": api_key}
            )
            try:
                response.raise_for_status()
            except HTTPStatusError as exc:
                body = response.text[:500]
                raise HTTPStatusError(
                    f"{exc} | response body: {body}", request=exc.request, response=exc.response
                ) from exc
