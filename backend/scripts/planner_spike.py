"""Planner spike (E4.4): fixed tool order against model-driven tool calling, and thinking on or off.

Run from `backend/` with Ollama and the Docker stack up: `uv run python -m scripts.planner_spike`.
Results are recorded in docs/decisions/004-planner.md.

1. Fixed order: `gather_facts` calls the three tools in code. Model-driven: Qwen3 4B is given the
   same tools and decides what to call. Over 10 runs each, how often are the right tools called
   with valid arguments?
2. The planner's valid-plan rate and latency with the model's thinking mode off and on.
"""

import argparse
import asyncio
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from langchain_ollama import ChatOllama

from app.agents.facts import TOOL_ORDER, gather_facts
from app.core.config import Settings, get_settings
from app.llm.ollama import OllamaProvider
from app.mcp.client import McpClient
from app.orchestration.errors import MissionFailedError
from scripts.planner_eval import SCENARIOS, Scenario, format_report, region_of, run_eval

# Rounds of model reply and tool results before a run is given up.
MAX_TURNS = 6

SYSTEM_PROMPT = (
    "You help plan satellite observations of wildfires. Before planning, gather the facts with "
    "the tools: the hotspots in the region, the satellite fleet, and the passes over the region. "
    "Use the region exactly as the operator gave it. Call every tool you need, then say 'done'."
)


@dataclass(frozen=True)
class ToolCall:
    """One tool call the model made, and whether it worked."""

    name: str
    arguments: dict[str, Any]
    ok: bool


def judge(calls: Sequence[ToolCall], region: Sequence[float]) -> tuple[bool, str]:
    """Whether the calls cover the three tools, with working calls and the operator's region."""
    names = {c.name for c in calls}
    missing = [name for name in TOOL_ORDER if name not in names]
    if missing:
        return False, f"never called {', '.join(missing)}"
    failed = [c.name for c in calls if not c.ok]
    if failed:
        return False, f"call failed: {', '.join(failed)}"
    for c in calls:
        given = c.arguments.get("region_bbox")
        if c.name != "list_satellites" and given != list(region):
            return False, f"{c.name} used region {given}, not {list(region)}"
    return True, f"{len(calls)} calls"


async def model_driven_run(
    chat: Any, tools: Sequence[BaseTool], objective: str, region: Sequence[float]
) -> tuple[bool, str]:
    """One model-driven run: let the model call tools until it stops, then judge the calls."""
    by_name = {tool.name: tool for tool in tools}
    messages: list[Any] = [
        SystemMessage(SYSTEM_PROMPT),
        HumanMessage(f"Objective: {objective}\nRegion [west, south, east, north]: {list(region)}"),
    ]
    calls: list[ToolCall] = []
    for _ in range(MAX_TURNS):
        reply = await chat.ainvoke(messages)
        messages.append(reply)
        if not reply.tool_calls:
            break
        for requested in reply.tool_calls:
            tool = by_name.get(requested["name"])
            if tool is None:
                calls.append(ToolCall(requested["name"], requested["args"], False))
                messages.append(ToolMessage("Unknown tool.", tool_call_id=requested["id"]))
                continue
            try:
                result = await tool.ainvoke(requested)
            except Exception as exc:  # noqa: BLE001 - invalid arguments are a result, not a crash
                calls.append(ToolCall(requested["name"], requested["args"], False))
                messages.append(ToolMessage(str(exc)[:200], tool_call_id=requested["id"]))
                continue
            failed = getattr(result, "status", "success") == "error"
            calls.append(ToolCall(requested["name"], requested["args"], not failed))
            messages.append(result)
    return judge(calls, region)


def chat_model(settings: Settings, reasoning: bool) -> ChatOllama:
    """The configured model with thinking mode on or off."""
    return ChatOllama(
        model=settings.llm_model,
        base_url=settings.ollama_base_url,
        temperature=0,
        reasoning=reasoning,
        client_kwargs={"timeout": settings.llm_timeout_s},
    )


def pick_scenarios(runs: int) -> Sequence[Scenario]:
    """`runs` scenarios spread evenly across the ten, so a short run still covers many regions."""
    runs = max(1, min(runs, len(SCENARIOS)))
    return [SCENARIOS[i * len(SCENARIOS) // runs] for i in range(runs)]


async def tool_calling_experiment(
    settings: Settings, scenarios: Sequence[Scenario], pause_s: float
) -> None:
    """Compare the fixed order with model-driven calling over `scenarios`."""
    client = McpClient(settings.mcp_satellite_ops_url)
    tools = await client.langchain_tools()
    chat = chat_model(settings, reasoning=False).bind_tools(list(tools))

    fixed_ok, fixed_s = 0, 0.0
    driven_ok, driven_s = 0, 0.0
    for number, scenario in enumerate(scenarios, start=1):
        region = region_of(scenario)

        started = time.perf_counter()
        try:
            await gather_facts(tools, region)
            fixed_ok += 1
            fixed = "ok"
        except MissionFailedError as exc:
            fixed = f"FAILED {exc}"
        fixed_s += time.perf_counter() - started

        started = time.perf_counter()
        passed, detail = await model_driven_run(chat, tools, scenario.objective, region)
        driven_ok += passed
        driven_s += time.perf_counter() - started
        verdict = "PASS" if passed else "FAIL"
        print(f"{number:>2}  fixed: {fixed:<6} model-driven: {verdict} ({detail})")
        # A pause between runs lets the GPU cool on a laptop.
        await asyncio.sleep(pause_s)

    total = len(scenarios)
    print(f"Fixed order:  {fixed_ok}/{total} ok, average {fixed_s / total:.1f} s")
    print(
        f"Model-driven: {driven_ok}/{total} right tools with valid arguments, "
        f"average {driven_s / total:.1f} s (needs 8 of 10 to be used)"
    )


async def thinking_experiment(
    settings: Settings, scenarios: Sequence[Scenario], pause_s: float
) -> None:
    """Plan `scenarios` with the model's thinking mode off, then on."""
    for reasoning in (False, True):
        provider = OllamaProvider(chat_model(settings, reasoning), settings.llm_model)
        print(f"\nThinking {'on' if reasoning else 'off'}")
        print(
            format_report(await run_eval(provider, settings.data_dir, scenarios, pause_s=pause_s))
        )
        await asyncio.sleep(pause_s)


async def main(runs: int, pause_s: float, thinking_only: bool) -> None:
    """Run both experiments on `runs` scenarios, pausing `pause_s` seconds between steps."""
    settings = get_settings()
    scenarios = pick_scenarios(runs)
    print(f"{len(scenarios)} scenarios per experiment")
    if not thinking_only:
        print("Experiment 1: fixed tool order against model-driven tool calling")
        await tool_calling_experiment(settings, scenarios, pause_s)
    print("\nExperiment 2: thinking mode for the planner")
    await thinking_experiment(settings, scenarios, pause_s)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=10, help="scenarios per experiment (1 to 10)")
    parser.add_argument("--pause-s", type=float, default=0.0, help="seconds to rest between steps")
    parser.add_argument(
        "--thinking-only", action="store_true", help="skip the tool-calling experiment"
    )
    arguments = parser.parse_args()
    asyncio.run(main(arguments.runs, arguments.pause_s, arguments.thinking_only))
