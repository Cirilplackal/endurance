"""A deterministic stand-in for the model, selected with LLM_PROVIDER=fake.

It lets the whole stack run with no Ollama, for end-to-end tests and demos. It answers each
schema the agents ask for by the schema's fields, so it does not import the agents.
"""

import re

from pydantic import BaseModel

from app.core.config import Settings
from app.llm.provider import LLMOutputError

# Objective words that ask for each sensor. Thermal is added when none match: it finds fires.
SENSOR_WORDS: dict[str, tuple[str, ...]] = {
    "thermal": ("fire", "heat", "hotspot", "thermal", "burn"),
    "optical": ("image", "imagery", "photo", "optical", "smoke", "visual"),
    "radar": ("radar", "cloud", "night", "through", "burn scar", "burned area", "sar"),
    "weather": ("weather", "wind", "humidity", "rain", "cloud cover"),
}
# The planner's numbered candidates, one per line: "3. satellite 2 (optical) over hotspot ...".
CANDIDATE_LINE = re.compile(r"^(\d+)\. satellite ", re.MULTILINE)
# The planner may pick at most this many passes; three gives each sensor a look.
MAX_PICKS = 3
# No digits anywhere: the report rejects any number that is not in its facts.
NARRATIVE_SUMMARY = (
    "The selected satellites observed the fires in the mission region. "
    "All satellite data in this report is simulated."
)
NARRATIVE_FOLLOW_UPS = ["Observe the strongest fire again on the next available pass."]


class FakeProvider:
    """An `LLMProvider` with fixed, sensible answers. No network, no randomness."""

    name = "fake:deterministic"

    @classmethod
    def from_settings(cls, _settings: Settings) -> FakeProvider:
        """Build the provider; it needs no settings."""
        return cls()

    async def generate_structured[T: BaseModel](
        self, *, system: str, user: str, schema: type[T]
    ) -> T:
        """Return a valid `schema` instance; raise `LLMOutputError` for an unknown schema."""
        fields = schema.model_fields
        if "required_capabilities" in fields:
            return schema.model_validate({"required_capabilities": capabilities_for(user)})
        if "picks" in fields:
            return schema.model_validate(picks_for(user))
        if "follow_ups" in fields:
            return schema.model_validate(
                {"summary": NARRATIVE_SUMMARY, "follow_ups": NARRATIVE_FOLLOW_UPS}
            )
        raise LLMOutputError(f"the fake provider has no answer for {schema.__name__}", "")


def capabilities_for(prompt: str) -> list[str]:
    """Sensors whose words appear in the prompt, in a fixed order; thermal when none do."""
    text = prompt.lower()
    chosen = [sensor for sensor, words in SENSOR_WORDS.items() if any(w in text for w in words)]
    return chosen or ["thermal"]


def picks_for(prompt: str) -> dict[str, object]:
    """The first passes of the numbered list, each with a reason, as the planner expects."""
    numbers = [int(n) for n in CANDIDATE_LINE.findall(prompt)][:MAX_PICKS]
    # No candidates in the prompt: pass 1 is out of range, so the planner retries and falls back.
    picks = [{"pass_number": n, "reason": "An early pass of a required sensor."} for n in numbers]
    return {
        "picks": picks or [{"pass_number": 1, "reason": "No candidates were listed."}],
        "summary": "Observe the fires with the earliest passes of the required sensors.",
    }
