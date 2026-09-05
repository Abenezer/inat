from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class AuthContext:
    auth_id: str
    org_id: str
    roles: tuple[str, ...]


class LLMClient(Protocol):
    async def complete(self, *, system: str, user: str) -> str: ...


class StorageClient(Protocol):
    async def put_object(
        self, *, bucket: str, key: str, data: bytes, content_type: str
    ) -> None: ...

    async def presign_get(self, *, bucket: str, key: str, expires_seconds: int) -> str: ...


class Notifier(Protocol):
    async def send(
        self, *, org_id: str, recipient: str, content: str, action_url: str | None = None
    ) -> None: ...


class SessionValidator(Protocol):
    async def validate(self, cookie: str) -> AuthContext | None: ...