"""Structured-output spike (E1.3): how reliably does the configured LLM return a MissionSpec?

Run from `backend/` with Ollama up: `uv run python -m scripts.llm_spike`.
Results are recorded in docs/decisions/001-structured-output.md.
"""

import asyncio
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import httpx

from app.core.config import get_settings
from app.llm.factory import create_llm_provider
from app.llm.prompts.mission_spec import MISSION_SPEC_SYSTEM_PROMPT
from app.llm.provider import LLMOutputError, LLMProvider
from app.schemas.mission import MissionSpec

OBJECTIVES: tuple[str, ...] = (
    "Monitor the wildfire spreading north of Los Angeles and tell me how fast it is moving.",
    "Check for active fires in the Amazon rainforest near Manaus.",
    "Map the burned area from the bushfires in New South Wales, Australia.",
    "A fire is threatening homes near Athens, Greece. Get eyes on it urgently.",
    "Track smoke plumes from the fires in British Columbia, Canada.",
    "What are the wind conditions around the fire in central Portugal?",
    "Routine check of fire activity across Kalimantan, Indonesia, this week.",
    "Assess fire damage in the Siberian taiga near Yakutsk through the heavy smoke.",
    "Detect new hotspots in the Western Cape of South Africa.",
    "Give me a full picture of the wildfire near Valparaiso, Chile: heat, smoke, wind.",
)

# Below this many valid replies out of 10, the decision note records a fallback.
PASS_THRESHOLD = 8


@dataclass(frozen=True)
class SpikeResult:
    """Outcome of one objective."""

    objective: str
    passed: bool
    latency_s: float
    # The validated spec as JSON on a pass, the reason on a fail.
    detail: str


async def run_spike(
    provider: LLMProvider,
    objectives: Sequence[str],
    clock: Callable[[], float] = time.perf_counter,
) -> list[SpikeResult]:
    """Send each objective to the provider and record validity and latency (seconds)."""
    results: list[SpikeResult] = []
    for objective in objectives:
        started = clock()
        try:
            spec = await provider.generate_structured(
                system=MISSION_SPEC_SYSTEM_PROMPT, user=objective, schema=MissionSpec
            )
        except LLMOutputError as exc:
            passed, detail = False, f"{exc} | raw: {exc.raw_output}"
        else:
            passed, detail = True, spec.model_dump_json(exclude={"objective"})
        results.append(SpikeResult(objective, passed, clock() - started, detail))
    return results


def format_report(results: Sequence[SpikeResult]) -> str:
    """One PASS or FAIL line per objective, then the total and average latency."""
    lines = [
        f"{'PASS' if r.passed else 'FAIL'}  {i:>2}  {r.latency_s:5.1f} s  {r.objective}\n"
        f"          {r.detail}"
        for i, r in enumerate(results, start=1)
    ]
    passed = sum(r.passed for r in results)
    average_s = sum(r.latency_s for r in results) / len(results) if results else 0.0
    lines.append(f"Total: {passed}/{len(results)} passed, average latency {average_s:.1f} s")
    return "\n".join(lines)


async def read_vram_mb(client: httpx.AsyncClient, base_url: str, model: str) -> float | None:
    """VRAM held by the loaded model in megabytes, from Ollama's `/api/ps`; None if not loaded."""
    response = await client.get(f"{base_url}/api/ps")
    response.raise_for_status()
    for loaded in response.json().get("models", []):
        if loaded.get("name") == model:
            return float(loaded["size_vram"]) / 1024**2
    return None


async def main() -> None:
    """Run the spike against the configured provider and print the report."""
    settings = get_settings()
    provider = create_llm_provider(settings)
    print(f"Provider: {provider.name}")

    # 1. Warm-up call so model load time does not skew the first latency.
    await run_spike(provider, OBJECTIVES[:1])

    # 2. The measured run.
    results = await run_spike(provider, OBJECTIVES)
    print(format_report(results))

    # 3. VRAM is only known for Ollama.
    if settings.llm_provider == "ollama":
        async with httpx.AsyncClient(timeout=settings.health_timeout_s) as client:
            vram_mb = await read_vram_mb(client, settings.ollama_base_url, settings.llm_model)
        print("VRAM: " + (f"{vram_mb:.0f} MB" if vram_mb is not None else "model not loaded"))

    passed = sum(r.passed for r in results)
    verdict = "meets" if passed >= PASS_THRESHOLD else "is below"
    print(f"Pass rate {verdict} the {PASS_THRESHOLD}/{len(results)} threshold.")


if __name__ == "__main__":
    asyncio.run(main())
