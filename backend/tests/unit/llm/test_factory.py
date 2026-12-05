"""Tests for choosing the LLM provider from configuration."""

import pytest

from app.core.config import Settings
from app.llm import factory
from app.llm.fake import FakeProvider as DeterministicProvider
from app.llm.ollama import OllamaProvider
from tests.factories import FakeProvider


def test_default_configuration_builds_ollama_provider() -> None:
    provider = factory.create_llm_provider(Settings(_env_file=None))

    assert isinstance(provider, OllamaProvider)


def test_provider_swapped_by_environment_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(factory.PROVIDERS, "scripted", lambda _settings: FakeProvider())
    monkeypatch.setenv("LLM_PROVIDER", "scripted")

    provider = factory.create_llm_provider(Settings(_env_file=None))

    assert provider.name == "fake:model"


def test_unknown_provider_raises_with_known_names() -> None:
    with pytest.raises(ValueError, match="Known providers: fake, ollama"):
        factory.create_llm_provider(Settings(_env_file=None, llm_provider="nope"))


def test_llm_provider_fake_builds_the_deterministic_provider() -> None:
    provider = factory.create_llm_provider(Settings(_env_file=None, llm_provider="fake"))

    assert isinstance(provider, DeterministicProvider)
