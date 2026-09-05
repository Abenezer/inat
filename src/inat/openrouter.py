import base64
from time import monotonic
from typing import Any

import instructor
from openai import AsyncOpenAI
from pydantic import BaseModel

from inat.ports import LLMResult, LLMUsage, StructuredResult


class OpenRouterLLM:
    def __init__(
        self, *, api_key: str, model: str, base_url: str = "https://openrouter.ai/api/v1"
    ) -> None:
        self._model = model
        self._raw = AsyncOpenAI(base_url=base_url, api_key=api_key)
        self._client = instructor.from_openai(self._raw, mode=instructor.Mode.JSON)

    async def complete(self, *, system: str, user: str) -> LLMResult:
        started = monotonic()
        completion = await self._raw.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        return LLMResult(
            text=_completion_text(completion),
            usage=_usage(completion, started),
        )

    async def ocr(self, *, system: str, data: bytes, content_type: str) -> LLMResult:
        started = monotonic()
        encoded = base64.b64encode(data).decode()
        completion = await self._raw.chat.completions.create(
            model=self._model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": system},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{content_type};base64,{encoded}"},
                        },
                    ],
                }
            ],
        )
        return LLMResult(
            text=_completion_text(completion),
            usage=_usage(completion, started),
        )

    async def extract[T: BaseModel](
        self, *, system: str, user: str, response_model: type[T]
    ) -> StructuredResult[T]:
        started = monotonic()
        data, completion = await self._client.chat.completions.create_with_completion(
            model=self._model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            response_model=response_model,
            max_retries=0,
        )
        return StructuredResult(data=data, usage=_usage(completion, started))


def _completion_text(completion: Any) -> str:
    if not completion.choices:
        raise ValueError("LLM returned no completion choices")
    return completion.choices[0].message.content or ""


def _usage(completion: Any, started: float) -> LLMUsage:
    raw = getattr(completion, "usage", None)
    if raw is None:
        return LLMUsage(model=getattr(completion, "model", ""), latency_ms=_latency_ms(started))
    return LLMUsage(
        model=getattr(completion, "model", ""),
        prompt_tokens=raw.prompt_tokens or 0,
        completion_tokens=raw.completion_tokens or 0,
        latency_ms=_latency_ms(started),
        cost=float(getattr(raw, "cost", 0.0) or 0.0),
    )


def _latency_ms(started: float) -> int:
    return int((monotonic() - started) * 1000)