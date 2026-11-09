import re
from datetime import date
from decimal import Decimal
from types import UnionType
from typing import Any, get_args, get_origin

from httpx import ConnectError, HTTPStatusError, Request, Response
from pydantic import BaseModel, EmailStr
from pydantic.fields import FieldInfo

from inat.ports import AuthContext, LLMResult, LLMUsage, StorageRef, StructuredResult


class FakeLLM:
    def __init__(
        self,
        response: str = "fake-llm-response",
        ocr_text: str | None = None,
        structured: dict[type[BaseModel], dict] | None = None,
        partial_payload: dict | None = None,
    ) -> None:
        self.response = response
        self.ocr_text = ocr_text if ocr_text is not None else response
        self.structured = structured or {}
        self.partial_payload = partial_payload
        self.calls: list[tuple[str, str]] = []
        self.ocr_calls: list[tuple[str, str]] = []
        self.extract_calls: list[tuple[str, str]] = []

    async def complete(self, *, system: str, user: str) -> LLMResult:
        self.calls.append((system, user))
        return LLMResult(text=self.response, usage=LLMUsage(model="fake-model"))

    async def ocr(self, *, system: str, data: bytes, content_type: str) -> LLMResult:
        self.ocr_calls.append((system, content_type))
        return LLMResult(text=self.ocr_text, usage=LLMUsage(model="fake-model"))

    async def extract[T: BaseModel](
        self, *, system: str, user: str, response_model: type[T], allow_partial: bool = False
    ) -> StructuredResult[T]:
        self.extract_calls.append((system, user))
        if allow_partial and self.partial_payload is not None:
            raw = {
                key: self.partial_payload.get(key)
                for key in response_model.model_fields
            }
            data = response_model.model_construct(**raw)
            return StructuredResult(
                data=data, usage=LLMUsage(model="fake-model"), partial=True
            )
        if response_model in self.structured:
            data = response_model.model_validate(self.structured[response_model])
        else:
            data = response_model(**_fake_values(response_model))
        return StructuredResult(data=data, usage=LLMUsage(model="fake-model"))


def _fake_values(model: type[BaseModel]) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for name, field in model.model_fields.items():
        values[name] = _fake_value(field.annotation, field)
    return values


def _fake_value(annotation: Any, field: FieldInfo | None = None) -> Any:
    if get_origin(annotation) is UnionType:
        args = get_args(annotation)
        annotation = next(a for a in args if a is not type(None))
    if annotation is str:
        pattern = _field_pattern(field)
        if pattern:
            return _match_pattern(pattern)
        return "fake-value"
    if annotation is int:
        return 1
    if annotation is float:
        return 1.0
    if annotation is Decimal:
        return Decimal("1.00")
    if annotation is date:
        return date(2026, 1, 1)
    if annotation is EmailStr:
        return "fake@example.com"
    if get_origin(annotation) is list:
        args = get_args(annotation)
        if not args:
            return []
        return [_fake_value(args[0])]
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return annotation(**_fake_values(annotation))
    raise NotImplementedError(f"fake has no value for field type {annotation!r}")


def _match_pattern(pattern: str) -> str:
    m = re.fullmatch(r"\^\\d\{(\d+)\}\$", pattern)
    if m:
        return "1" * int(m.group(1))
    return "fake-value"


def _field_pattern(field: FieldInfo | None) -> str | None:
    if field is None:
        return None
    for metadata in field.metadata:
        pattern = getattr(metadata, "pattern", None)
        if isinstance(pattern, str):
            return pattern
    return None


class FakeStorage:
    def __init__(self) -> None:
        self.objects: list[dict] = []

    async def put_object(
        self, *, org_id: str, object_key: str, data: bytes, content_type: str
    ) -> StorageRef:
        self.objects.append(
            {"org_id": org_id, "object_key": object_key, "data": data, "content_type": content_type}
        )
        return StorageRef(bucket="documents", object_key=object_key)

    async def get_object(self, *, org_id: str, object_key: str) -> bytes:
        return next(o["data"] for o in self.objects if o["object_key"] == object_key)

    async def presign_get(
        self, *, org_id: str, object_key: str, expires_seconds: int = 900
    ) -> str:
        return f"https://storage.example/{object_key}?expires={expires_seconds}"


class FakeStorageChecker:
    def __init__(self) -> None:
        self.checked: list[Any] = []
        self.error: Exception | None = None

    async def __call__(self, config: Any) -> None:
        self.checked.append(config)
        if self.error is not None:
            raise self.error


class FakeNotifier:
    def __init__(self) -> None:
        self.messages: list[dict] = []

    async def send(
        self,
        *,
        org_id: str,
        recipient: str,
        content: str,
        action_url: str | None = None,
        channels: list[str] | None = None,
    ) -> None:
        self.messages.append(
            {
                "org_id": org_id,
                "recipient": recipient,
                "content": content,
                "action_url": action_url,
                "channels": channels,
            }
        )


class FakeSessionValidator:
    def __init__(self, auth: AuthContext | None = None) -> None:
        self.auth = auth or AuthContext(
            auth_id="user-1",
            org_id="org-cdt",
            roles=("member",),
            name="Test User",
            email="t@example.com",
        )
        self.calls: list[dict] = []

    async def validate(
        self, *, cookie: str | None = None, api_key: str | None = None
    ) -> AuthContext | None:
        self.calls.append({"cookie": cookie, "api_key": api_key})
        return self.auth


class FakeWebhook:
    def __init__(self) -> None:
        self.posts: list[dict] = []
        self.failures: dict[str, int] = {}
        self.status_failures: dict[str, list[int]] = {}

    async def post(self, *, url: str, payload: dict, api_key: str) -> None:
        self.posts.append({"url": url, "payload": payload, "api_key": api_key})
        statuses = self.status_failures.get(url)
        if statuses:
            status = statuses.pop(0)
            request = Request("POST", url)
            response = Response(status, request=request, text=f"webhook {url} returned {status}")
            raise HTTPStatusError(
                f"webhook {url} returned {status}", request=request, response=response
            )
        remaining = self.failures.get(url, 0)
        if remaining > 0:
            self.failures[url] = remaining - 1
            raise ConnectError(f"webhook {url} unreachable")
