# 004 — The planner: how it gathers facts and what the model decides

- Date: 2026-11-17
- Issue: E4.4 (#41); the unfinished spike moved to E5.5 (#56)
- Status: accepted, with part of the spike still to run

## Question
1. Can Qwen3 4B plan from a numbered list of candidate passes, at least 8 times in 10?
2. Should the planner gather its facts in a fixed order, or let the model call the tools?
3. Should the model think before it answers?

## Design that was built
- **Facts come from MCP tools only**, in a fixed order: `get_hotspots`, `list_satellites`,
  `find_passes` (`agents/facts.py`). No agent module imports the database, a service or the
  HTTP client; a test checks the imports.
- **The model only picks numbers.** Code keeps at most 30 candidate passes (usable satellites,
  the earliest pass per satellite and hotspot, strongest fires first) and numbers them from 1.
  The model returns pass numbers with a one-sentence reason each, and code builds the
  assignments, so the model never writes a satellite ID, a hotspot ID or a time.
- **Every plan is checked by `validate_plan`.** A reply that is not valid, names an unknown or
  repeated number, or fails the safety check is sent back once with the problem stated. After a
  second bad reply the greedy planner makes the plan. `MissionPlan.planner` says which one made it.
- **Thinking mode is off**, as in decision 001: it adds latency and the output is constrained
  by a JSON schema either way.

## Evaluation of the shipped design
`backend/scripts/planner_eval.py`: 10 objectives, each with a region (the eight watched regions,
two used twice). The fleet, the synthetic hotspots and the passes are built from the seed
files and the pass finder, then given to the same commander and planner the app uses.
Provider `ollama:qwen3:4b`, temperature 0, thinking off, RTX 4050 6 GB.

| Measure | Result |
|---|---|
| Planned by the LLM | **10 of 10** (threshold 8) |
| Valid plans (passed `validate_plan`) | 10 of 10 |
| Greedy fallback | 0 of 10 |
| Average latency, parse and plan together | 5.8 s (2.1 to 8.0 s; the first call took 19.6 s while the model loaded) |
| Objectives that needed the retry | 1 of 10 (the retry succeeded) |

The threshold is met, so no change to the design was needed (the ticket's fallback, letting the
model only rank the candidates, is not triggered).

## Spike: fixed tool order against model-driven calling (partial)
Run on 3 of the 10 scenarios; the full run is E5.5.

| Approach | Result | Time per run |
|---|---|---|
| Fixed order (code calls the three tools) | 3 of 3 ok | under 1 s |
| Model-driven (Qwen3 4B given the same tools) | 2 of 3 right tools with valid arguments | about 140 s |

The one model-driven failure was a `get_hotspots` call that errored. The time is high because
every tool result, with hundreds of passes, is fed back into the model's context, which is
4096 tokens by default. Three runs cannot show whether the rate reaches 8 in 10, but they point
the same way: no gain in reliability, and about 100 times the time.

## Spike: thinking mode on and off
Not run (the laptop overheated and the run was stopped). Moved to E5.5 (#56).

## Decision
1. **Take the LLM path** for choosing passes: 10 of 10 is above the 8 in 10 threshold.
2. **Keep the fixed tool order.** Facts are not something the model should be trusted to fetch,
   and the partial numbers give no reason to change.
3. **Keep thinking off** until E5.5 measures it.
4. **Keep the greedy planner as the fallback**, and `validate_plan` as the gate for both.

## Open points
- E5.5 (#56) runs the spike in full. If model-driven calling reaches 8 in 10, or thinking mode
  gives a clearly better valid-plan rate at acceptable latency, this note and the code change
  together.
- The eval uses 24 hours of passes over one region at a time. A real region can have hundreds
  of passes; the 30-pass cut keeps the prompt short, but a pass the cut drops can never be
  chosen. That is intended, and the greedy fallback does not use the cut.
