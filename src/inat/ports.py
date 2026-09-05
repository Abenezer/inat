from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class AuthContext:
    auth_id: str
    org_id: str
    roles: tuple[str, ...]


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


class LLMClient(Protocol):
    async def complete(self, *, system: str, user: str) -> LLMResult: ...

    async def ocr(self, *, system: str, data: bytes, content_type: str) -> LLMResult: ...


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
        self, *, org_id: str, recipient: str, content: str, action_url: str | None = None
    ) -> None: ...


class SessionValidator(Protocol):
    async def validate(self, cookie: str) -> AuthContext | None: ...