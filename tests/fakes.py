from inat.ports import AuthContext


class FakeLLM:
    def __init__(self, response: str = "fake-llm-response") -> None:
        self.response = response
        self.calls: list[tuple[str, str]] = []

    async def complete(self, *, system: str, user: str) -> str:
        self.calls.append((system, user))
        return self.response


class FakeStorage:
    def __init__(self) -> None:
        self.objects: list[dict] = []

    async def put_object(self, *, bucket: str, key: str, data: bytes, content_type: str) -> None:
        self.objects.append(
            {"bucket": bucket, "key": key, "data": data, "content_type": content_type}
        )

    async def presign_get(self, *, bucket: str, key: str, expires_seconds: int) -> str:
        return f"https://storage.example/{bucket}/{key}?expires={expires_seconds}"


class FakeNotifier:
    def __init__(self) -> None:
        self.messages: list[dict] = []

    async def send(
        self, *, org_id: str, recipient: str, content: str, action_url: str | None = None
    ) -> None:
        self.messages.append(
            {"org_id": org_id, "recipient": recipient, "content": content, "action_url": action_url}
        )


class FakeSessionValidator:
    def __init__(self, auth: AuthContext | None = None) -> None:
        self.auth = auth or AuthContext(auth_id="user-1", org_id="org-1", roles=("member",))

    async def validate(self, cookie: str) -> AuthContext | None:
        return self.auth