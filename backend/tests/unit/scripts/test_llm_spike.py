"""Tests for the structured-output spike script, using a fake provider and clock."""

import httpx

from scripts.llm_spike import OBJECTIVES, SpikeResult, format_report, read_vram_mb, run_spike
from tests.factories import VALID_MISSION_SPEC_JSON, FakeClock, FakeProvider


def test_spike_has_ten_distinct_sample_objectives() -> None:
    assert len(set(OBJECTIVES)) == 10


async def test_run_spike_marks_valid_and_invalid_replies() -> None:
    provider = FakeProvider(VALID_MISSION_SPEC_JSON, "not json")

    results = await run_spike(provider, ["first", "second"], clock=FakeClock(step_s=1.5))

    assert [r.passed for r in results] == [True, False]
    assert "not json" in results[1].detail


async def test_run_spike_measures_latency_per_objective() -> None:
    provider = FakeProvider(VALID_MISSION_SPEC_JSON)

    results = await run_spike(provider, ["first"], clock=FakeClock(step_s=1.5))

    assert results[0].latency_s == 1.5


def test_report_prints_pass_or_fail_per_objective_and_a_total() -> None:
    results = [
        SpikeResult("first", True, 1.0, "{}"),
        SpikeResult("second", False, 3.0, "invalid output"),
    ]

    lines = format_report(results).splitlines()

    assert lines[0].startswith("PASS   1") and lines[0].endswith("first")
    assert lines[2].startswith("FAIL   2") and lines[2].endswith("second")
    assert lines[-1] == "Total: 1/2 passed, average latency 2.0 s"


def _ollama_ps(models: list[dict[str, object]]) -> httpx.AsyncClient:
    """HTTP client whose `/api/ps` lists `models` as loaded."""
    transport = httpx.MockTransport(lambda _request: httpx.Response(200, json={"models": models}))
    return httpx.AsyncClient(transport=transport)


async def test_read_vram_returns_megabytes_for_loaded_model() -> None:
    client = _ollama_ps([{"name": "qwen3:4b", "size_vram": 2 * 1024**3}])

    assert await read_vram_mb(client, "http://ollama.test", "qwen3:4b") == 2048.0


async def test_read_vram_returns_none_when_model_not_loaded() -> None:
    client = _ollama_ps([])

    assert await read_vram_mb(client, "http://ollama.test", "qwen3:4b") is None
