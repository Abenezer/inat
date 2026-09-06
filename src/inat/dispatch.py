import asyncio
import logging
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from httpx import HTTPError
from taskiq import AsyncBroker

from inat.connectors import Connector, ConnectorService
from inat.db import Mongo
from inat.documents import (
    Document,
    DocumentStatus,
    audit_entry,
    from_document_mongo,
)
from inat.ports import Notifier, StorageClient, WebhookClient
from inat.settings import SettingsService

logger = logging.getLogger(__name__)


@dataclass
class DispatchService:
    mongo: Mongo
    storage: StorageClient
    webhook: WebhookClient
    notifier: Notifier
    settings: SettingsService
    connectors: ConnectorService
    broker: AsyncBroker
    max_attempts: int = 5
    retry_base_seconds: float = 60.0

    async def submit(self, document_id: UUID, org_id: str) -> None:
        task = self.broker.find_task("dispatch_document")
        assert task is not None, "dispatch_document task must be registered"
        await task.kiq(str(document_id), org_id)

    async def run(self, document_id: UUID, org_id: str) -> None:
        data = await self.mongo.documents(org_id).find_one({"_id": str(document_id)})
        if data is None:
            return
        doc = from_document_mongo(data)
        if doc.status == DocumentStatus.approved:
            targets = await self.connectors.matching(org_id, doc.document_type)
            await self._update(doc, {"status": DocumentStatus.dispatching.value})
            await self._audit(
                doc, org_id, "DispatchStarted", connectors=[c.name for c in targets]
            )
        elif doc.status == DocumentStatus.dispatching:
            targets = await self.connectors.matching(org_id, doc.document_type)
        else:
            return

        file_url = None
        if doc.file_ref:
            file_url = await self.storage.presign_get(
                org_id=org_id, object_key=doc.file_ref["objectKey"], expires_seconds=900
            )
        payload = {
            "documentId": str(doc.id),
            "documentType": doc.document_type,
            "metadata": doc.metadata,
            "summary": doc.summary,
            "extractedText": doc.extracted_text,
            "submittedBy": doc.submitted_by,
            "orgId": org_id,
            "fileUrl": file_url,
        }
        results: list[dict[str, Any]] = []
        failures: list[dict[str, Any]] = []
        for target in targets:
            delivered, attempts, error = await self._deliver(target, payload)
            if delivered:
                results.append(
                    {"connector": target.name, "status": "delivered", "attempts": attempts}
                )
                await self._audit(doc, org_id, "DispatchSucceeded", connector=target.name)
            else:
                results.append(
                    {
                        "connector": target.name,
                        "status": "failed",
                        "attempts": attempts,
                        "error": error,
                    }
                )
                failures.append({"connector": target.name, "error": error})

        if failures:
            logger.warning("dispatch failed for %s: %s", doc.id, failures)
            await self._update(
                doc,
                {
                    "status": DocumentStatus.dispatch_failed.value,
                    "dispatch_results": results,
                },
            )
            await self._audit(doc, org_id, "DispatchFailed", failures=failures)
            await self._notify(
                doc,
                f"Document {doc.doc_number} dispatch failed: "
                + "; ".join(f"{f['connector']}: {f['error']}" for f in failures),
            )
        else:
            await self._update(
                doc,
                {"status": DocumentStatus.completed.value, "dispatch_results": results},
            )
            names = ", ".join(r["connector"] for r in results) or "no connectors"
            await self._audit(doc, org_id, "DispatchSucceeded", connectors=names)
            await self._notify(
                doc, f"Document {doc.doc_number} dispatched successfully ({names})."
            )

    async def _deliver(
        self, target: Connector, payload: dict[str, Any]
    ) -> tuple[bool, int, str | None]:
        error: str | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                await self.webhook.post(
                    url=target.url, payload=payload, api_key=target.api_key
                )
                return True, attempt, None
            except HTTPError as exc:
                error = str(exc)
                if attempt < self.max_attempts:
                    await asyncio.sleep(self.retry_base_seconds * (2 ** (attempt - 1)))
        return False, self.max_attempts, error

    async def _update(self, doc: Document, fields: dict[str, Any]) -> None:
        await self.mongo.documents(doc.org_id).update_one(
            {"_id": str(doc.id)}, {"$set": fields}
        )

    async def _audit(self, doc: Document, org_id: str, action: str, **detail: Any) -> None:
        await self.mongo.documents(org_id).update_one(
            {"_id": str(doc.id)},
            {"$push": {"audit": audit_entry(action, **detail)}},
        )

    async def _notify(self, doc: Document, content: str) -> None:
        phone = (await self.settings.get(doc.org_id))["notificationPhone"]
        if not phone:
            return
        try:
            await self.notifier.send(
                org_id=doc.org_id, recipient=phone, content=content
            )
        except HTTPError as exc:
            logger.warning("dispatch notification failed for %s: %s", doc.id, exc)
