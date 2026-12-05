"""Tests for the deterministic provider used with LLM_PROVIDER=fake."""

import re

import pytest
from pydantic import BaseModel

from app.agents.commander import CapabilityChoice
from app.agents.planner import PlannerReply
from app.llm.fake import MAX_PICKS, FakeProvider, capabilities_for, picks_for
from app.llm.provider import LLMOutputError
from app.schemas.mission import SensorType
from app.schemas.report import NarrativeReply

CANDIDATES = "\n".join(
    f"{n}. satellite {n % 4 + 1} (thermal) over hotspot 7 at minute {n * 10}" for n in range(1, 6)
)


async def test_it_answers_the_commander_with_the_sensors_the_objective_names() -> None:
    choice = await FakeProvider().generate_structured(
        system="", user="Objective: Map the burn scar through the smoke.", schema=CapabilityChoice
    )

    assert choice.required_capabilities == [
        SensorType.THERMAL,
        SensorType.OPTICAL,
        SensorType.RADAR,
    ]


def test_an_objective_with_no_sensor_words_gets_thermal() -> None:
    assert capabilities_for("Objective: Look into it.") == ["thermal"]


async def test_it_picks_the_first_listed_passes_up_to_the_limit() -> None:
    reply = await FakeProvider().generate_structured(
        system="", user=f"Candidates:\n{CANDIDATES}", schema=PlannerReply
    )

    assert [pick.pass_number for pick in reply.picks] == list(range(1, MAX_PICKS + 1))


def test_a_prompt_with_no_candidates_still_gives_a_valid_reply() -> None:
    reply = PlannerReply.model_validate(picks_for("No passes."))

    assert [pick.pass_number for pick in reply.picks] == [1]


async def test_the_narrative_contains_no_numbers() -> None:
    reply = await FakeProvider().generate_structured(system="", user="", schema=NarrativeReply)

    # The report refuses a narrative with any number that is not in its facts.
    assert not re.search(r"\d", reply.summary + " ".join(reply.follow_ups))


async def test_the_same_prompt_always_gives_the_same_answer() -> None:
    first = await FakeProvider().generate_structured(
        system="", user=CANDIDATES, schema=PlannerReply
    )
    second = await FakeProvider().generate_structured(
        system="", user=CANDIDATES, schema=PlannerReply
    )

    assert first == second


class Unknown(BaseModel):
    """A schema none of the agents uses."""

    value: int


async def test_an_unknown_schema_raises_an_output_error() -> None:
    with pytest.raises(LLMOutputError, match="no answer for Unknown"):
        await FakeProvider().generate_structured(system="", user="", schema=Unknown)
