"""The LLM provider interface. Agents depend on this, never on a vendor SDK."""

from typing import Protocol

from pydantic import BaseModel


class LLMOutputError(Exception):
    """The model replied, but the reply does not satisfy the requested schema."""

    def __init__(self, message: str, raw_output: str) -> None:
        super().__init__(message)
        self.raw_output = raw_output


class LLMProvider(Protocol):
    """A chat model that can return output validated against a Pydantic schema."""

    @property
    def name(self) -> str:
        """Provider and model, for logs and reports, for example `ollama:qwen3:4b`."""
        ...

    async def generate_structured[T: BaseModel](
        self, *, system: str, user: str, schema: type[T]
    ) -> T:
        """Return a validated `schema` instance, or raise `LLMOutputError`."""
        ...
