# 001 — Structured output from Qwen3 4B

- Date: 2026-11-15
- Issue: E1.3 (#3)
- Status: accepted

## Question
Can `qwen3:4b` on Ollama return a valid `MissionSpec` at least 8 times in 10, so that
the agents in Sprint 4 can rely on LLM structured output?

## Method
`backend/scripts/llm_spike.py` sends 10 wildfire objectives through the `LLMProvider`
interface and validates each reply against `MissionSpec`
(`backend/app/schemas/mission.py`).

- Provider: `OllamaProvider` over `ChatOllama` (`langchain-ollama` 1.1.0), Ollama 0.40.16.
- Ollama JSON-schema mode: the schema's JSON schema is passed as `format`.
- Temperature 0, Qwen3 thinking off, context 4096 tokens.
- One warm-up call before the measured run, so model load time is excluded.
- Hardware: NVIDIA RTX 4050 Laptop GPU, 6 GB VRAM, model 100% on GPU.

Rerun with `cd backend` then `uv run python -m scripts.llm_spike`.

## Result

| Measure | Value |
|---|---|
| Schema-valid replies | 10 of 10 |
| Average latency | 1.7 s per objective (range 1.5–2.1 s) |
| VRAM held by the model | 3033 MB of 6141 MB |

Schema validity is not the same as correctness. Reading the 10 specs by hand:

- **Capabilities: mostly sensible.** Wind → `weather`, burned area → `radar`, hotspots →
  `thermal`. One clear miss: "through the heavy smoke" got `optical` and `thermal`, not `radar`.
- **Bounding boxes: unreliable.** Only 3 of 10 boxes clearly cover the place named.
  Five miss it entirely (Athens, Kalimantan, Yakutsk, Western Cape with the longitude
  sign flipped, Valparaíso); the rest only touch it at an edge.
- **Priority: not discriminating.** 9 of 10 came back `high`, including objectives with
  no stated risk to people.

## Decision
1. **Take the LLM path.** The rate is 10 in 10, above the 8 in 10 threshold, so the
   agents use `LLMProvider.generate_structured` with JSON-schema mode. No fallback is
   needed for validity; the greedy planner stays a fallback, as in `docs/plan.md`.
2. **The LLM is not the source of coordinates.** `region_bbox` comes from the operator's
   request (`POST /missions` already carries it) and is copied into the spec. The
   Commander's output for that field is discarded. This follows hard rule 1: the model
   interprets intent, it does not supply facts.
3. **Keep every LLM call behind validation.** A reply that fails the schema raises
   `LLMOutputError`; Sprint 4 decides the retry count and when to fall back.

## Fallback, if the rate drops below 8 in 10
Not triggered. If a later model, prompt or schema change brings the rate under 8 in 10,
in order: (1) simplify the schema (flatter, fewer free-text fields) and keep JSON-schema
mode; (2) make the greedy planner primary and use the LLM only for summaries.

## Open points for Sprint 4
- Priority needs a tighter prompt or a deterministic rule; the current output carries
  little information. **Resolved in E4.1:** priority comes from the operator, as `priority` on
  `POST /missions`, and is stored in `missions.priority`; the LLM no longer decides it.
- 10 objectives is a small sample. Keep the spike script and rerun it when the model,
  prompt or schema changes.
- Thinking mode was not measured. It is off because extraction does not need it and it
  adds latency; revisit for the Planner, which reasons over candidate passes.
