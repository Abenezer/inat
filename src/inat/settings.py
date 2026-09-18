from inat.db import Mongo

BUSINESS_CONTEXT_MAX_LENGTH = 4000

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

## Notes
# Anything else that helps: terminology, numbering styles, document quirks.
"""


class SettingsService:
    def __init__(self, *, mongo: Mongo) -> None:
        self._mongo = mongo

    async def get(self, org_id: str) -> dict[str, str]:
        data = await self._mongo.tenant_db(org_id)["settings"].find_one({"_id": "tenant"})
        business_context = (data or {}).get("businessContext") or ""
        return {
            "notificationPhone": (data or {}).get("notificationPhone", ""),
            "businessContext": business_context or BUSINESS_CONTEXT_TEMPLATE,
            "businessContextTemplate": BUSINESS_CONTEXT_TEMPLATE,
        }

    async def business_context(self, org_id: str) -> str:
        """The stored business context as authored, empty when unset."""
        data = await self._mongo.tenant_db(org_id)["settings"].find_one({"_id": "tenant"})
        return str((data or {}).get("businessContext") or "")

    async def update(
        self, org_id: str, notification_phone: str, business_context: str | None = None
    ) -> dict[str, str]:
        set_fields: dict[str, str] = {"notificationPhone": notification_phone}
        unset_fields: dict[str, str] = {}
        if business_context is not None:
            if business_context.strip():
                set_fields["businessContext"] = business_context
            else:
                unset_fields["businessContext"] = ""
        update: dict[str, object] = {"$set": set_fields}
        if unset_fields:
            update["$unset"] = unset_fields
        await self._mongo.tenant_db(org_id)["settings"].update_one(
            {"_id": "tenant"}, update, upsert=True
        )
        return await self.get(org_id)
