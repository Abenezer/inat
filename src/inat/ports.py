from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import BaseModel


@dataclass(frozen=True)
class AuthContext:
    auth_id: str
    org_id: str
    roles: tuple[str, ...]
    name: str = ""
    email: str = ""


@dataclass(frozen=True)
class StorageRef:
    bucket: str
    object_key: str


@dataclass(frozen=True)
class LLMUsage:
    model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    cost: float = 0.0


@dataclass(frozen=True)
class LLMResult:
    text: str
    usage: LLMUsage


@dataclass(frozen=True)
class StructuredResult[T]:
    data: T
    usage: LLMUsage
    partial: bool = False


class LLMClient(Protocol):
    async def complete(self, *, system: str, user: str) -> LLMResult: ...

    async def ocr(self, *, system: str, data: bytes, content_type: str) -> LLMResult: ...

    async def extract[T: BaseModel](
        self, *, system: str, user: str, response_model: type[T], allow_partial: bool = False
    ) -> StructuredResult[T]: ...


class StorageClient(Protocol):
    async def put_object(
        self, *, org_id: str, object_key: str, data: bytes, content_type: str
    ) -> StorageRef: ...

    async def get_object(self, *, org_id: str, object_key: str) -> bytes: ...

    async def presign_get(
        self, *, org_id: str, object_key: str, expires_seconds: int = 900
    ) -> str: ...


class Notifier(Protocol):
    async def send(
        self,
        *,
        org_id: str,
        recipient: str,
        content: str,
        action_url: str | None = None,
        channels: list[str] | None = None,
    ) -> None: ...


class SessionValidator(Protocol):
    async def validate(
        self, *, cookie: str | None = None, api_key: str | None = None
    ) -> AuthContext | None: ...


class WebhookClient(Protocol):
    async def post(self, *, url: str, payload: dict[str, Any], api_key: str) -> None: ...