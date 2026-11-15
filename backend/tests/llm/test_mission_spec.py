"""Live check that the configured LLM returns a valid MissionSpec. Needs Ollama (`-m llm`)."""

import pytest

from app.core.config import Settings
from app.llm.factory import create_llm_provider
from app.llm.prompts.mission_spec import MISSION_SPEC_SYSTEM_PROMPT
from app.schemas.mission import MissionSpec, SensorType

pytestmark = pytest.mark.llm


async def test_wind_objective_yields_valid_spec_with_weather_capability() -> None:
    provider = create_llm_provider(Settings())

    spec = await provider.generate_structured(
        system=MISSION_SPEC_SYSTEM_PROMPT,
        user="What are the wind conditions around the fire in central Portugal?",
        schema=MissionSpec,
    )

    assert SensorType.WEATHER in spec.required_capabilities
