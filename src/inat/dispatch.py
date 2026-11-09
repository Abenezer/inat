import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from httpx import HTTPError, HTTPStatusError
from taskiq import AsyncBroker

from inat.connectors import (
    EFOY_BILL_CONTRACT,
    EFOY_INVOICE_CONTRACT,
    EFOY_WITHHOLDING_RECEIVABLE_CONTRACT,
    Connector,
    ConnectorService,
)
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


def _payload_for_contract(target: Connector, payload: dict[str, Any]) -> dict[str, Any]:
    """Adapt the generic intake envelope to the connector's target contract."""
    if target.contract == EFOY_INVOICE_CONTRACT:
        return _efoy_invoice_payload(payload)
    if target.contract == EFOY_BILL_CONTRACT:
        return _efoy_bill_payload(payload)
    if target.contract == EFOY_WITHHOLDING_RECEIVABLE_CONTRACT:
        return _efoy_withholding_receivable_payload(payload)
    return payload


def _efoy_invoice_payload(payload: dict[str, Any]) -> dict[str, Any]:
    metadata = payload.get("metadata") or {}
    return {
        "customerName": metadata.get("customerName"),
        "customerTin": metadata.get("customerTin") or None,
        "invoiceReferenceNumber": metadata.get("invoiceNumber") or None,
        "referenceDate": metadata.get("date") or None,
        "fileUrl": payload.get("fileUrl"),
        "lineItems": [
            {
                "description": item.get("description") or "",
                "quantity": _as_decimal(item.get("quantity")),
                "unitPrice": _as_decimal(item.get("unitPrice")),
                "vatRate": _as_decimal(item.get("vatRate")),
            }
            for item in metadata.get("lineItems") or []
            if isinstance(item, dict)
        ],
    }


def _efoy_bill_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Map an incoming-invoice document to efoy's bill-intake contract."""
    metadata = payload.get("metadata") or {}
    return {
        "sourceDocumentId": payload.get("documentId"),
        "sourceSystem": "inat",
        "vendorName": metadata.get("supplierName"),
        "vendorTin": metadata.get("supplierTin") or None,
        "categoryName": metadata.get("category") or None,
        "vendorReceiptRef": metadata.get("invoiceNumber") or None,
        "mrc": metadata.get("mrc") or None,
        "billDate": metadata.get("date") or None,
        "totalAmount": _as_decimal(metadata.get("amount")),
        "fileUrl": payload.get("fileUrl"),
        "lineItems": [
            {
                "description": item.get("description") or "",
                "quantity": _as_decimal(item.get("quantity")),
                "unitPrice": _as_decimal(item.get("unitPrice")),
                "vatRate": _as_decimal(item.get("vatRate")),
            }
            for item in metadata.get("lineItems") or []
            if isinstance(item, dict)
        ],
    }


def _efoy_withholding_receivable_payload(
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Map a withholding-receivable document to efoy's receipt-intake contract.

    The receipt carries no line items: efoy records the single actual withheld
    amount against the outgoing invoice named by ``invoiceNumber``. The receipt
    is the evidence of a claim against the tax authority, so it only annotates
    the invoice and never changes its expected withholding or amount due.
    """
    metadata = payload.get("metadata") or {}
    return {
        "sourceSystem": "inat",
        "sourceDocumentId": payload.get("documentId"),
        "receiptNumber": metadata.get("refNo"),
        "receiptDate": metadata.get("date") or None,
        "customerName": metadata.get("customerName"),
        "customerTin": metadata.get("customerTin") or None,
        "invoiceNumber": metadata.get("invoiceNumber") or None,
        "grossAmount": _as_decimal(metadata.get("amount")),
        "rate": _as_decimal(metadata.get("rate")),
        "withheldAmount": _as_decimal(metadata.get("withholdAmount")),
        "fileUrl": payload.get("fileUrl"),
    }


def _as_decimal(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _is_retryable(exc: HTTPError) -> bool:
    """Only transient failures deserve another delivery attempt.

    A 4xx is the target rejecting the payload (for example efoy's 409 when an
    invoice number already belongs to another customer), so retrying it cannot
    change the outcome; 5xx, timeouts, 408 and 429 remain retryable.
    """
    if isinstance(exc, HTTPStatusError):
        status = exc.response.status_code
        return status >= 500 or status in (408, 429)
    return True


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

    async def recover_stale(self) -> list[UUID]:
        """Re-enqueue dispatches left in Dispatching by a server restart.

        A dispatch task that died mid-retry (e.g. the in-memory broker's task
        pool is lost when uvicorn restarts) leaves the document in Dispatching
        forever. Anything older than the longest possible retry cycle is
        assumed dead and re-submitted; run() continues from the Dispatching
        state. In-flight dispatches always finish well before the cutoff.
        """
        grace = self.retry_base_seconds * (2**self.max_attempts - 1) + 300
        cutoff = datetime.now(UTC) - timedelta(seconds=grace)
        recovered: list[UUID] = []
        for org_id in await self.mongo.tenant_org_ids():
            cursor = self.mongo.documents(org_id).find(
                {"status": DocumentStatus.dispatching.value}
            )
            async for data in cursor:
                doc = from_document_mongo(data)
                started = max(
                    (
                        datetime.fromisoformat(event["time"])
                        for event in doc.audit
                        if event.get("action") == "DispatchStarted" and event.get("time")
                    ),
                    default=None,
                )
                if started is not None and started.tzinfo is None:
                    started = started.replace(tzinfo=UTC)
                if started is None or started < cutoff:
                    await self.submit(doc.id, org_id)
                    recovered.append(doc.id)
        return recovered

    async def run(self, document_id: UUID, org_id: str) -> None:
        data = await self.mongo.documents(org_id).find_one({"_id": str(document_id)})
        if data is None:
            return
        doc = from_document_mongo(data)
        first_attempt = doc.status == DocumentStatus.approved
        if doc.status in (DocumentStatus.approved, DocumentStatus.dispatching):
            targets = await self.connectors.matching(org_id, doc.document_type)
        else:
            return

        file_url = None
        if doc.file_ref:
            # Cover the whole retry window: the connector reuses this URL across
            # delivery attempts, so a 900s URL would expire before the last retry.
            presign_seconds = max(
                900, int(self.retry_base_seconds * (2**self.max_attempts - 1)) + 300
            )
            file_url = await self.storage.presign_get(
                org_id=org_id,
                object_key=doc.file_ref["objectKey"],
                expires_seconds=presign_seconds,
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
        requests: list[dict[str, Any]] = [
            {
                "connector": target.name,
                "url": target.url,
                "payload": _payload_for_contract(target, payload),
            }
            for target in targets
        ]
        if first_attempt:
            await self._update(doc, {"status": DocumentStatus.dispatching.value})
            await self._audit(
                doc,
                org_id,
                "DispatchStarted",
                connectors=[c.name for c in targets],
                requests=requests,
            )

        results: list[dict[str, Any]] = []
        failures: list[dict[str, Any]] = []
        for target, request in zip(targets, requests, strict=True):
            body = request["payload"]
            delivered, attempts, error = await self._deliver(target, body)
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
        attempts = 0
        for attempt in range(1, self.max_attempts + 1):
            attempts = attempt
            try:
                await self.webhook.post(
                    url=target.url, payload=payload, api_key=target.api_key
                )
                return True, attempt, None
            except HTTPError as exc:
                error = str(exc)
                if not _is_retryable(exc):
                    break
                if attempt < self.max_attempts:
                    await asyncio.sleep(self.retry_base_seconds * (2 ** (attempt - 1)))
        return False, attempts, error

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
        settings = await self.settings.get(doc.org_id)
        phone = settings["notificationPhone"]
        channels = settings["notificationChannels"]
        if not phone or not channels:
            return
        try:
            await self.notifier.send(
                org_id=doc.org_id, recipient=phone, content=content, channels=channels
            )
        except HTTPError as exc:
            logger.warning("dispatch notification failed for %s: %s", doc.id, exc)
