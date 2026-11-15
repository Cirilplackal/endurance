"""LLM provider backed by a local Ollama server, through LangChain's ChatOllama."""

from typing import Self

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama
from pydantic import BaseModel, ValidationError

from app.core.config import Settings
from app.llm.provider import LLMOutputError


class OllamaProvider:
    """Structured output from an Ollama model, constrained by the schema's JSON schema."""

    def __init__(self, chat: BaseChatModel, model: str) -> None:
        self._chat = chat
        self._model = model

    @classmethod
    def from_settings(cls, settings: Settings) -> Self:
        """Build the provider from `OLLAMA_BASE_URL`, `LLM_MODEL` and `LLM_TIMEOUT_S`."""
        chat = ChatOllama(
            model=settings.llm_model,
            base_url=settings.ollama_base_url,
            # Deterministic output; the same objective should give the same spec.
            temperature=0,
            # Qwen3 thinking adds latency and no benefit for schema-constrained extraction.
            reasoning=False,
            client_kwargs={"timeout": settings.llm_timeout_s},
        )
        return cls(chat, settings.llm_model)

    @property
    def name(self) -> str:
        """Provider and model, for logs and reports."""
        return f"ollama:{self._model}"

    async def generate_structured[T: BaseModel](
        self, *, system: str, user: str, schema: type[T]
    ) -> T:
        """Return a validated `schema` instance, or raise `LLMOutputError`."""
        # Ollama's JSON-schema mode constrains decoding to the schema's shape.
        reply = await self._chat.ainvoke(
            [SystemMessage(system), HumanMessage(user)],
            format=schema.model_json_schema(),
        )
        raw = reply.text
        try:
            return schema.model_validate_json(raw)
        except ValidationError as exc:
            raise LLMOutputError(_summarise(exc), raw) from exc


def _summarise(exc: ValidationError) -> str:
    """One line listing each failed field and why."""
    return "; ".join(
        f"{'.'.join(str(part) for part in error['loc']) or 'output'}: {error['msg']}"
        for error in exc.errors()
    )
