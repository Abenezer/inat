from dataclasses import asdict, dataclass
from typing import Any

from inat.db import Mongo
from inat.storage import StorageConfig, StorageConfigChecker, check_storage_config

BUSINESS_CONTEXT_MAX_LENGTH = 4000

NOTIFICATION_CHANNELS: tuple[str, ...] = ("EMAIL", "TELEGRAM", "SMS")
DEFAULT_NOTIFICATION_CHANNELS: tuple[str, ...] = ("TELEGRAM", "EMAIL")

BUSINESS_CONTEXT_TEMPLATE = """# Business context — what the AI should know about our business.
# This text is given to the AI that classifies documents, extracts their
# fields, and writes summaries. Free text — edit freely, remove these guides.

## Customers
# Names, spellings and aliases the AI should recognize, e.g.
#   "ACME" in our documents always means ACME Ltd.

## Vendors
# Suppliers and their abbreviations, e.g.
#   DMS = Example Medical Supplies

## Products
# Products/services we sell, to sharpen line-item descriptions, e.g.

# Line items are not limited to this list — use the printed wording
# verbatim when nothing in the list matches.

## Expense categories
# Expense categories incoming bills are filed under, exactly as they appear
# in your expense system. For every incoming invoice the AI picks one of
# these, preferring a specific category and using a group's catch-all
# ("Other …") when nothing specific fits. List every category, one per line,
# e.g.
#   Rental expenses
#   Office Supplies
#   Other operating & facility expenses

## Notes
# Anything else that helps: terminology, numbering styles, document quirks.
"""


class SettingsError(Exception):
    pass


@dataclass(frozen=True)
class StorageUpdate:
    enabled: bool
    config: StorageConfig | None = None


def _mask_secret(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 4:
        return "****"
    return f"****{value[-4:]}"


def _storage_payload(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raw = {}
    return {
        "enabled": bool(raw),
        "bucket": str(raw.get("bucket") or ""),
        "endpoint": str(raw.get("endpoint") or ""),
        "region": str(raw.get("region") or ""),
        "secure": bool(raw.get("secure", False)),
        "pathStyle": bool(raw.get("path_style", True)),
        "accessKey": _mask_secret(str(raw.get("access_key") or "")),
        "secretKey": _mask_secret(str(raw.get("secret_key") or "")),
    }


def _channels(data: dict[str, Any]) -> list[str]:
    if "notificationChannels" not in data:
        return list(DEFAULT_NOTIFICATION_CHANNELS)
    return [str(channel) for channel in (data.get("notificationChannels") or [])]


class SettingsService:
    def __init__(
        self, *, mongo: Mongo, check_storage: StorageConfigChecker = check_storage_config
    ) -> None:
        self._mongo = mongo
        self._check_storage = check_storage

    async def _raw(self, org_id: str) -> dict[str, Any]:
        return (await self._mongo.tenant_db(org_id)["settings"].find_one({"_id": "tenant"})) or {}

    async def get(self, org_id: str) -> dict[str, Any]:
        data = await self._raw(org_id)
        business_context = data.get("businessContext") or ""
        return {
            "notificationPhone": data.get("notificationPhone", ""),
            "notificationChannels": _channels(data),
            "businessContext": business_context or BUSINESS_CONTEXT_TEMPLATE,
            "businessContextTemplate": BUSINESS_CONTEXT_TEMPLATE,
            "storage": _storage_payload(data.get("storage_config")),
        }

    async def business_context(self, org_id: str) -> str:
        """The stored business context as authored, empty when unset."""
        data = await self._raw(org_id)
        return str(data.get("businessContext") or "")

    async def update(
        self,
        org_id: str,
        notification_phone: str,
        business_context: str | None = None,
        storage: StorageUpdate | None = None,
        notification_channels: list[str] | None = None,
    ) -> dict[str, Any]:
        set_fields: dict[str, Any] = {"notificationPhone": notification_phone}
        unset_fields: dict[str, str] = {}
        if notification_channels is not None:
            invalid = [c for c in notification_channels if c not in NOTIFICATION_CHANNELS]
            if invalid:
                raise SettingsError(
                    f"unknown notification channel(s): {', '.join(invalid)}"
                )
            set_fields["notificationChannels"] = list(notification_channels)
        if business_context is not None:
            if business_context.strip():
                set_fields["businessContext"] = business_context
            else:
                unset_fields["businessContext"] = ""
        if storage is not None:
            if not storage.enabled:
                unset_fields["storage_config"] = ""
            else:
                if storage.config is None:
                    raise SettingsError("storage config is required when enabling custom storage")
                existing = (await self._raw(org_id)).get("storage_config") or {}
                config = self._resolve_storage_config(storage.config, existing)
                try:
                    await self._check_storage(config)
                except Exception as exc:
                    raise SettingsError(str(exc)) from exc
                set_fields["storage_config"] = asdict(config)
        update: dict[str, Any] = {"$set": set_fields}
        if unset_fields:
            update["$unset"] = unset_fields
        await self._mongo.tenant_db(org_id)["settings"].update_one(
            {"_id": "tenant"}, update, upsert=True
        )
        return await self.get(org_id)

    @staticmethod
    def _resolve_storage_config(storage: StorageConfig, existing: dict[str, Any]) -> StorageConfig:
        access_key = storage.access_key or str(existing.get("access_key") or "")
        secret_key = storage.secret_key or str(existing.get("secret_key") or "")
        if not storage.bucket or not storage.endpoint:
            raise SettingsError("storage bucket and endpoint are required")
        if not access_key or not secret_key:
            raise SettingsError(
                "storage access key and secret key are required when enabling custom storage"
            )
        return StorageConfig(
            bucket=storage.bucket,
            endpoint=storage.endpoint,
            access_key=access_key,
            secret_key=secret_key,
            region=storage.region,
            secure=storage.secure,
            path_style=storage.path_style,
        )
