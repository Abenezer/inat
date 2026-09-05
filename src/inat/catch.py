import httpx


class CatchNotifier:
    def __init__(self, *, base_url: str, api_key: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key

    async def send(
        self, *, org_id: str, recipient: str, content: str, action_url: str | None = None
    ) -> None:
        payload: dict = {"recipient": recipient, "text": content}
        if action_url:
            payload["actionUrl"] = action_url
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self._base_url}/messages",
                json=payload,
                headers={"Authorization": f"Bearer {self._api_key}"},
            )
            response.raise_for_status()