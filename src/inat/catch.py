import httpx
from httpx import AsyncBaseTransport


class CatchNotifier:
    def __init__(
        self, *, base_url: str, api_key: str, transport: AsyncBaseTransport | None = None
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._transport = transport

    async def send(
        self,
        *,
        org_id: str,
        recipient: str,
        content: str,
        action_url: str | None = None,
        channels: list[str] | None = None,
    ) -> None:
        payload: dict = {
            "organizationId": org_id,
            "sender": {"type": "system", "address": "in@"},
            "recipient": _recipient(recipient),
            "content": content,
        }
        if channels is not None:
            payload["channels"] = channels
        if action_url:
            payload["actions"] = [{"text": "Review", "url": action_url}]
        async with httpx.AsyncClient(transport=self._transport) as client:
            response = await client.post(
                f"{self._base_url}/messages",
                json=payload,
                headers={"X-API-KEY": self._api_key},
            )
            response.raise_for_status()


def _recipient(recipient: str) -> dict[str, str]:
    stripped = recipient[1:] if recipient.startswith("+") else recipient
    if stripped.isdigit():
        return {"phone": recipient}
    return {"catchId": recipient}