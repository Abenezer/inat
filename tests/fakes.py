from inat.ports import AuthContext, LLMResult, LLMUsage, StorageRef


class FakeLLM:
    def __init__(self, response: str = "fake-llm-response", ocr_text: str | None = None) -> None:
        self.response = response
        self.ocr_text = ocr_text if ocr_text is not None else response
        self.calls: list[tuple[str, str]] = []
        self.ocr_calls: list[tuple[str, str]] = []

    async def complete(self, *, system: str, user: str) -> LLMResult:
        self.calls.append((system, user))
        return LLMResult(text=self.response, usage=LLMUsage(model="fake-model"))

    async def ocr(self, *, system: str, data: bytes, content_type: str) -> LLMResult:
        self.ocr_calls.append((system, content_type))
        return LLMResult(text=self.ocr_text, usage=LLMUsage(model="fake-model"))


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

    async def presign_get(self, *, org_id: str, object_key: str, expires_seconds: int = 900) -> str:
        return f"https://storage.example/{object_key}?expires={expires_seconds}"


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