# Phase 1 plan

**Goal:** an operator creates a wildfire mission, three agents plan it through MCP
tools, the operator approves, the simulated satellites execute it, and every capture
is recorded and shown on a 3D globe.

**Size:** 6 sprints, 31 tasks, plus a seventh sprint for work held back, about 35 hours with AI-assisted development.
**Dates:** Mon 16 Nov to Sun 6 Dec 2026.

## Scope

| Area | In Phase 1 | Later |
|---|---|---|
| Mission | Create, plan, approve or reject, execute, complete | Plan editing, competing missions |
| Agent orchestration | LangGraph with Commander, Planner, Safety | The other 4 roles |
| LangChain | `ChatOllama`, structured output, `langchain-mcp-adapters` | RAG chains |
| MCP | 1 server, 5 tools, Streamable HTTP | Servers 2–4, dynamic discovery |
| Execution | Deterministic pass finder, simulated observations | Failure injection, recovery |
| Capture info | One observation record per capture, capture panel | Observation fusion |
| Visualization | CesiumJS globe, orbits, hotspots, footprints, replay | Other dashboard modules |
| Data | NASA FIRMS with synthetic fallback | Copernicus, Open-Meteo |

## Design decisions

1. Execution is time-accelerated: the backend steps the sim clock forward to find passes, and the UI replays them.
2. The Planner chooses among candidate passes from `find_passes`. A greedy Python planner is the fallback.
3. Three LLM calls per mission: parse the objective, choose the plan, write the report.
4. One orbit formula in Python (truth) and TypeScript (animation), kept equal by a parity test.
5. Server-sent events for mission progress.
6. Offline globe imagery; no paid token required.
7. The MCP server is a thin adapter over the backend API.

## Sprints

| Sprint | Dates | Goal | Done when |
|---|---|---|---|
| 1 — Foundation and fleet simulation | 16–18 Nov | Stack runs; fleet simulated | Fleet API returns positions that change with sim time; Qwen3 spike recorded |
| 2 — Globe and fleet view | 19–22 Nov | Fleet visible in 3D | Four satellites orbit the globe and match backend positions |
| 3 — MCP and wildfire data | 23–25 Nov | Tools and hotspots | A script calls all 5 tools; hotspots show with FIRMS on or off |
| 4 — Mission, agents, approval | 26–29 Nov | Agents plan a mission | A mission pauses for approval, survives a restart, resumes |
| 5 — Execution and capture view | 30 Nov–2 Dec | Missions execute | Captures appear live on the globe and in the capture panel |
| 6 — Report, audit, demo | 3–6 Dec | Complete and demonstrable | Full run passes offline; demo recorded |
| 7 — Planner spike and hardening | after Phase 1 | Open questions closed | The held planner spike (E5.5, #56) is finished and its decision recorded |

Tasks are tracked as GitHub issues, one milestone per sprint.

## Critical path

E1.1 → E1.4 → E1.5 → E3.2 → E3.3 → E3.4 → E4.4 → E5.1 → E5.3 → E6.3

## Decision points

| After | Check | If it fails |
|---|---|---|
| E1.3 | Qwen3 4B gives valid structured output 8 times in 10 | Simpler schemas with JSON-schema mode; then greedy planner as primary |
| E2.1 | Globe works within 1.5 hours | Hand-drawn orthographic globe for Phase 1 |
| E4.4 | 8 of 10 objectives give a valid plan | Planner only ranks candidate passes |
| Each week | That week's acceptance checks pass | Apply the cut line |

## Cut line

Drop in this order if a sprint overruns: region picker on the globe (use preset
regions), audit view (keep the table and API only), report styling.

## Phase 1 is finished when

Checked on 2026-12-12. Two points hold with a limit, stated under them.

- [x] **1.** A mission can be created from the UI with an objective and a region.
  Proof: [demo](demo.md), [`mission-form.test.tsx`](../frontend/src/components/missions/mission-form.test.tsx),
  [browser test](../frontend/e2e/mission-flow.spec.ts).
- [x] **2.** Three agent roles run in LangGraph and use MCP tools through LangChain.
  Proof: [the graph](../backend/app/orchestration/graph.py), [the nodes](../backend/app/agents/nodes.py),
  [approve scenario](../backend/tests/e2e/test_mission_approve.py).
  Limit: the Planner and the execute step call the tools; the Commander and the Safety step call
  none, by design.
- [x] **3.** Safety checks are deterministic and block an invalid plan.
  Proof: [`safety.py`](../backend/app/agents/safety.py), [`test_safety.py`](../backend/tests/unit/agents/test_safety.py).
  The check does not see other missions' captures ([#69](https://github.com/Cirilplackal/endurance/issues/69));
  execution refuses those.
- [x] **4.** The workflow pauses for approval and survives a restart.
  Proof: [restart scenario](../backend/tests/e2e/test_mission_restart.py).
- [x] **5.** Approved missions execute and produce capture records.
  Proof: [approve](../backend/tests/e2e/test_mission_approve.py) and [reject](../backend/tests/e2e/test_mission_reject.py)
  scenarios, [capture table](screenshots/e5-4-capture-panel/01-selected-capture.jpg).
- [x] **6.** The globe shows satellites, orbits, hotspots, footprints and captures.
  Proof: [globe](screenshots/readme/globe.jpg), [footprint in a replay](screenshots/e5-3-globe-replay/02-replay-at-capture-footprint.jpg),
  [recording](demo/endurance-demo-synthetic.mp4).
- [x] **7.** A report and an audit trail exist for every mission.
  Proof: [report](screenshots/readme/report.jpg), [audit trail](screenshots/e6-2-audit-trail/02-failed-mission-trail.jpg),
  [approve scenario](../backend/tests/e2e/test_mission_approve.py).
  Limit: every mission has an audit trail, but only a completed mission has a report; a rejected or
  failed mission has none.
- [x] **8.** All of it works offline on synthetic data.
  Proof: [network-blocked scenarios](../backend/tests/e2e/test_no_network.py) with the fake model; with
  the real model, Ollama runs on the same machine. Container images and the model are downloaded once.
