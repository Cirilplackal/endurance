"""Commander, parse step: turn the operator's objective into a `MissionSpec`.

The model decides one thing: which sensors the objective needs. The region and the priority
are the operator's and are copied across, never read from the model (decision 001).
"""

from pydantic import BaseModel, Field

from app.llm.prompts.commander_parse import COMMANDER_PARSE_SYSTEM_PROMPT
from app.llm.provider import LLMOutputError, LLMProvider
from app.orchestration.errors import MissionFailedError
from app.schemas.geo import BboxTuple
from app.schemas.mission import MissionSpec, Priority, SensorType


class CapabilityChoice(BaseModel):
    """The commander's whole answer."""

    required_capabilities: list[SensorType] = Field(min_length=1)


async def parse_objective(
    provider: LLMProvider, objective: str, region_bbox: BboxTuple, priority: Priority
) -> MissionSpec:
    """Ask the model for the sensors `objective` needs; one retry if the reply is not valid."""
    user = f"Objective: {objective}"
    try:
        try:
            choice = await provider.generate_structured(
                system=COMMANDER_PARSE_SYSTEM_PROMPT, user=user, schema=CapabilityChoice
            )
        except LLMOutputError as first:
            retry = f"{user}\n\nYour previous reply was rejected: {first}. Reply again."
            choice = await provider.generate_structured(
                system=COMMANDER_PARSE_SYSTEM_PROMPT, user=retry, schema=CapabilityChoice
            )
    except LLMOutputError as exc:
        raise MissionFailedError(
            f"The commander could not work out which sensors the objective needs: {exc}"
        ) from exc
    except Exception as exc:  # noqa: BLE001 - an unreachable model ends the mission with a reason
        raise MissionFailedError(
            f"The language model could not be reached: {str(exc)[:200]}"
        ) from exc

    # `dict.fromkeys` drops repeats and keeps the model's order.
    capabilities = list(dict.fromkeys(choice.required_capabilities))
    return MissionSpec(
        objective=objective,
        region_bbox=region_bbox,
        required_capabilities=capabilities,
        priority=priority,
    )
