"""Provider-neutral LangChain adapter for structured model calls."""

import json
from dataclasses import dataclass
from time import perf_counter
from typing import Any, Protocol

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from acli.intelligence.prompts import PROMPT_VERSION, system_prompt


@dataclass(frozen=True)
class ProviderCall:
    """Validated structured model result and provider usage metadata."""

    value: BaseModel
    provider: str
    model: str
    prompt_version: str
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int


class StructuredProvider(Protocol):
    """Small seam implemented by LangChain models and deterministic test doubles."""

    async def invoke(
        self,
        *,
        task: str,
        output_schema: type[BaseModel],
        source_text: str,
        trusted_context: dict[str, Any],
    ) -> ProviderCall: ...


class LangChainStructuredProvider:
    """Call a configured LangChain chat model with a strict Pydantic schema.

    No provider or model is chosen here. Callers must inject a reviewed model;
    inference remains disabled by default until ADR-002 is closed.
    """

    def __init__(self, model: BaseChatModel, *, provider_name: str) -> None:
        self._model = model
        self._provider_name = provider_name
        self._model_name = str(getattr(model, "model_name", type(model).__name__))

    async def invoke(
        self,
        *,
        task: str,
        output_schema: type[BaseModel],
        source_text: str,
        trusted_context: dict[str, Any],
    ) -> ProviderCall:
        structured = self._model.with_structured_output(output_schema, include_raw=True)
        user_data = json.dumps(
            {"trusted_context": trusted_context, "untrusted_message": source_text},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        started = perf_counter()
        response = await structured.ainvoke(
            [
                SystemMessage(content=system_prompt(task)),
                HumanMessage(content=user_data),
            ]
        )
        latency_ms = max(0, int((perf_counter() - started) * 1000))
        if not isinstance(response, dict):
            raise TypeError("structured provider returned an invalid response envelope")
        parsed = response.get("parsed")
        raw = response.get("raw")
        if not isinstance(parsed, output_schema):
            raise ValueError("structured provider did not return a schema-valid result")
        usage = getattr(raw, "usage_metadata", None)
        input_tokens = usage.get("input_tokens") if isinstance(usage, dict) else None
        output_tokens = usage.get("output_tokens") if isinstance(usage, dict) else None
        return ProviderCall(
            value=parsed,
            provider=self._provider_name,
            model=self._model_name,
            prompt_version=PROMPT_VERSION,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
        )
