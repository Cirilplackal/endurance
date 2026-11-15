"""Tests for the Ollama provider, using a fake chat model (no network)."""

import pytest
from langchain_ollama import ChatOllama

from app.core.config import Settings
from app.llm.ollama import OllamaProvider
from app.llm.provider import LLMOutputError
from app.schemas.mission import MissionSpec
from tests.factories import VALID_MISSION_SPEC_JSON, fake_chat


async def test_valid_reply_returns_schema_instance() -> None:
    provider = OllamaProvider(fake_chat(VALID_MISSION_SPEC_JSON), "qwen3:4b")

    spec = await provider.generate_structured(system="s", user="u", schema=MissionSpec)

    assert isinstance(spec, MissionSpec)
    assert spec.priority == "high"


async def test_reply_that_is_not_json_raises_output_error_with_raw_text() -> None:
    provider = OllamaProvider(fake_chat("Sure! Here is the plan."), "qwen3:4b")

    with pytest.raises(LLMOutputError) as caught:
        await provider.generate_structured(system="s", user="u", schema=MissionSpec)

    assert caught.value.raw_output == "Sure! Here is the plan."


async def test_reply_missing_a_field_names_the_field() -> None:
    provider = OllamaProvider(fake_chat('{"objective": "x", "region_bbox": [0, 0, 1, 1]}'), "m")

    with pytest.raises(LLMOutputError, match="required_capabilities"):
        await provider.generate_structured(system="s", user="u", schema=MissionSpec)


def test_name_states_provider_and_model() -> None:
    assert OllamaProvider(fake_chat("{}"), "qwen3:4b").name == "ollama:qwen3:4b"


def test_from_settings_uses_configured_model_and_url() -> None:
    settings = Settings(llm_model="qwen3:8b", ollama_base_url="http://ollama.test:11434")

    provider = OllamaProvider.from_settings(settings)

    chat = provider._chat
    assert isinstance(chat, ChatOllama)
    assert chat.model == "qwen3:8b"
    assert chat.base_url == "http://ollama.test:11434"
    assert provider.name == "ollama:qwen3:8b"
