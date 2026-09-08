from uuid import uuid4

from inat.connectors import Connector, connector_payload


def _connector(api_key: str) -> Connector:
    return Connector(
        id=uuid4(),
        org_id="org-cdt",
        name="erp",
        url="http://erp.example/hook",
        api_key=api_key,
    )


async def test_payload_masks_long_api_key() -> None:
    payload = connector_payload(_connector("key_abc123"))
    assert payload["apiKey"] == "****c123"


async def test_payload_masks_short_api_key() -> None:
    payload = connector_payload(_connector("abc"))
    assert payload["apiKey"] == "****"


async def test_payload_empty_api_key_stays_empty() -> None:
    payload = connector_payload(_connector(""))
    assert payload["apiKey"] == ""


async def test_payload_never_leaks_full_key() -> None:
    key = "super-secret-erp-key-9876"
    payload = connector_payload(_connector(key))
    assert key not in payload["apiKey"]
