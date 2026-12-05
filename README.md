# ENDURANCE

An autonomous space mission orchestration platform. AI agents coordinate a fleet of
simulated satellites to detect and monitor wildfires, under human supervision.

> ENDURANCE is a simulation and decision-support system. All satellite positions,
> telemetry and observations are simulated. It does not control real spacecraft.

## Status
Phase 1 is in progress: sprints 1 to 5 are complete and sprint 6 is under way. Scope and sprint goals are in
`docs/plan.md`; current work is in the [issues](../../issues).

| Sprint | Goal | Status |
|---|---|---|
| 1 — Foundation and fleet simulation | The stack runs and the fleet is simulated | Done |
| 2 — Globe and fleet view | Satellites orbit a 3D globe | Done |
| 3 — MCP and wildfire data | Agent tools and wildfire hotspots | Done |
| 4 — Mission, agents and approval | Agents plan a mission and wait for approval | Done |
| 5 — Execution and capture view | Approved missions execute; captures are shown live | Done, except the planner spike held for sprint 7 (E5.5) |
| 6 — Report, audit and demo | Mission report, audit trail and demo | In progress (E6.1 report, E6.2 audit trail and E6.3 end-to-end tests done) |
| 7 — Planner spike and hardening | The held planner spike (E5.5) | Planned |

### What works today
- **Local stack:** `docker compose up --build` starts PostgreSQL, the FastAPI backend and the satellite-ops MCP server (five tools for the fleet, hotspots, passes and simulated observations, at `http://localhost:8100/mcp`), then migrates the database and seeds the fleet.
- **Fleet simulation:** deterministic satellite positions, sensor footprint test, and battery and storage rules in `backend/app/simulation/`.
- **API:** `GET /health` (database, Ollama and MCP server), `GET /fleet`, `GET /fleet/{id}` (with `?at=<sim minutes>` for replay) and `GET /sim/clock` and `GET /hotspots?bbox=w,s,e,n`, plus `POST /missions` (starts planning, answers 202), `GET /missions`, `GET /missions/{id}`, `POST /missions/{id}/decision` (approve or reject), `GET /missions/{id}/observations` (its stored captures), `GET /missions/{id}/audit` (its audit trail) and `GET /missions/{id}/events` (a live event stream), plus the internal `POST /internal/passes` and `POST /internal/observations` (stores a capture and charges the satellite when given a `mission_id`, a preview otherwise) that finds when each satellite will fly over hotspots in a region. Every response is labelled `"simulated": true`.
- **Local LLM:** a provider over `ChatOllama` for `qwen3:4b`, with a structured-output test recorded in `docs/decisions/001-structured-output.md`.
- **Frontend:** the app shell (top bar and icon rail) in the graphite design system.
- **Globe:** a 3D globe on the Overview page that rotates and zooms. It is drawn from a local Natural Earth land outline, with no map token and no network requests. See `docs/decisions/002-globe.md`.
- **Wildfire data:** the backend stores hotspots in PostgreSQL. With a free `FIRMS_MAP_KEY` it fetches real NASA FIRMS detections; with no key, or if FIRMS fails, it uses 40 synthetic incidents (labelled `simulated`). The synthetic set is seeded on startup. `GET /hotspots?bbox=...` refreshes a region and returns its hotspots.
- **Satellites:** the four satellites move along their orbit lines on the globe, drawn in the browser from the same orbit formula as the backend. Click one, or its row in the fleet panel, to select it.
- **Hotspots:** the globe draws fires as 6 px outlined squares in `signal-fire`, from eight watched fire-prone regions (northern California, Amazon basin, Portugal, central Africa, Siberia, south-east Australia, Kalimantan, Alberta), refreshed every 60 seconds. Click one to see its position, brightness (K), confidence, detection time and source in the inspector: "NASA FIRMS" for real data, "Simulated" for the synthetic fallback. A count line on the globe reads "4 assets · N hotspots", with dashes if the backend is down. Choosing a hotspot clears the selected satellite, and the reverse.
- **Sim clock:** the top bar shows `SIM yyyy-mm-dd hh:mm:ssZ` with play and pause (or the space bar), speeds 1×, 60×, 300× and 1200×, and a Live control. Live follows the backend clock from one `GET /sim/clock` reading, with no polling; choosing a speed or pausing switches to a local clock. With reduced motion set in the operating system, the view starts paused.
- **Fleet panel:** beside the globe, a list of the four satellites with status, battery and storage, and an inspector for the selected one. The top bar shows "Link nominal" or "Link down". Data comes from `GET /fleet`, refreshed every 5 seconds, and is labelled Simulated.
- **Missions page:** the Missions module in the icon rail (`/missions`). Write an objective, choose one of the eight watched regions and a priority, and create the mission; the form blocks an empty objective and says so beside the field. The page follows the mission live on a server-sent event stream (it falls back to a refresh every 2 seconds if the stream fails), then shows the plan as a table (asset callsign, target, pass start as sim time, reason) with a "Generated" tag when the model chose it or "Rule-based" when the fallback planner did, and the safety result with each issue in plain words. "Approve plan" is the one white button and is disabled when the safety check failed; "Reject" asks for confirmation and an optional note. A failed mission shows its reason. On the globe the mission region is outlined in blue and the planned targets are bracketed. Screenshots in `docs/screenshots/e4-6-mission-control/`.
- **Execution view and replay:** with a mission open, each satellite it assigns gets a footprint on the globe (blue outline, 8% fill) that follows the satellite, and once the mission has captures a Replay button appears over the globe. Replay sets the sim clock to two seconds of real time before the first capture and plays on at a speed that fits the run (Pause, speed and Live in the top bar work as usual; Live ends the replay). As the clock passes each capture a thin line joins the satellite, where it was, to the hotspot for half a second, and the hotspot square changes from outlined to filled. Hotspots stay filled once observed, on the Overview too, and the count line reads `4 assets · 56 hotspots · 3 observed`. With reduced motion set there is no line, only the fill. `GET /hotspots` now carries `observed_at_min`. Screenshots in `docs/screenshots/e5-3-globe-replay/`.
- **Audit trail:** every agent step (with its duration, the model, and whether a retry or the fallback was used), every MCP tool call, the operator's decision and note, every status change, and every failure or skipped capture is recorded for the mission in the `audit_events` table. The Missions page shows it as a table (time to the millisecond, kind, actor, summary); pressing a time opens that event's payload as JSON. A write that fails is logged and never stops a mission. Screenshots in `docs/screenshots/e6-2-audit-trail/`.
- **Mission report:** a Report panel on a finished mission: the result line, Targets (position, detection and combined confidence, captures, source), Satellites used and Skipped captures (with the reason) as tables, then the Narrative below, tagged "Generated" (with the model named) or "Template" (with why). Every row carries its origin: NASA FIRMS for real hotspots, "Simulated" for the simulation. Missions reported before E6.1 show their one-line report. Screenshots in `docs/screenshots/e6-1-mission-report/`.
- **Capture table, inspector and timeline:** below the globe on the Missions page, a Captures table lists every capture of the open mission in time order (sim time, asset, target, reading with its unit, confidence, source `Simulated`) and grows as captures arrive; before execution it is one line of text. Choosing a row selects that capture's asset and hotspot on the globe, keeps its capture line, stops the sim clock at the capture time and opens the capture in the inspector column on the right (every stored value, with a Simulated tag). A Timeline panel lists the mission events (status changes, agent steps, tool calls, plan, captures, report) with UTC timestamps. Screenshots in `docs/screenshots/e5-4-capture-panel/`.
- **Mission workflow:** a LangGraph graph with an approval pause, checkpointed in PostgreSQL. The Commander turns an objective into the sensors it needs, and the Planner reads the fleet, hotspots and passes through MCP tools and chooses observations from a numbered list of candidate passes. Every plan passes a deterministic safety check before an operator sees it; if the model reply is bad twice, a rule-based planner takes over and the plan says so. A mission runs to `awaiting_approval` and waits; approving continues the run, rejecting ends it, and a restart loses nothing. Approving a plan executes it: the assigned satellites become `tasked`, each capture is stored in the `observations` table at its planned sim time through the `simulate_observation` MCP tool (battery and storage charged, recharge applied between captures, a capture that fails its check skipped and recorded), and the satellites are released at the end. A finished mission gets a report: the facts (targets with a combined confidence, satellites used, skipped captures with their reasons) are assembled in Python from stored data, and one model call writes a short summary and follow-ups from those facts only. A reply that contains a number the facts do not contain is rejected, and if the model fails a plain template is written and the report says so. `uv run python -m scripts.planner_eval` plans 10 objectives with the local model (needs Ollama).
- **End-to-end tests:** four whole-mission scenarios run on real PostgreSQL, the in-process MCP server and synthetic hotspots, with the network blocked: approve (objective to report and audit trail), reject (nothing executes), a backend rebuilt while the mission waits for approval, and the rule-based fallback after two bad model replies. A Playwright test drives the same flow in the browser. Both use `LLM_PROVIDER=fake`, a model stand-in with fixed answers, which also lets the whole app run without Ollama. Screenshots in `docs/screenshots/e6-3-e2e-tests/`.
- **CI:** lint, type checks, tests (end-to-end included) and a production build on every push.

Not built yet: the architecture write-up and the demo (Sprint 6), and the planner spike (sprint 7).

## Stack
Next.js 16 on Node.js 26 LTS, TypeScript, Tailwind CSS 4, CesiumJS with Resium · Python 3.14, FastAPI,
SQLAlchemy, PostgreSQL 18 · LangGraph, LangChain, Ollama (`qwen3:4b`) · MCP Python SDK ·
Docker Compose. Everything runs locally; no paid service is required.

## Fleet
| Satellite | Capability |
|---|---|
| ORION | Optical imaging |
| TARS | Radar (SAR) |
| PEGASUS | Thermal imaging |
| OBLIVION | Weather |

## Documentation
- `AGENTS.md` — conventions for contributors and AI coding agents
- `docs/contracts.md` — data model, API and MCP tool contracts
- `docs/design-system.md` — UI design system
- `docs/plan.md` — Phase 1 plan
- `docs/decisions/` — decision notes, one per spike or structural choice

## Setup
Needs Docker, Node.js 26 (`.nvmrc`) with pnpm, uv, and Ollama running on the host.

1. Copy `.env.example` to `.env`.
2. Start Postgres, the backend and the MCP server: `docker compose up --build`. The backend migrates the database and seeds the four satellites on every start.
3. Check the stack: `curl http://localhost:8000/health` returns `{"db":"ok","ollama":"ok"}`.
4. Start the frontend: `pnpm --dir frontend install`, then `pnpm --dir frontend dev`, and open `http://localhost:3000`. `dev` and `build` first copy the globe's static files into `frontend/public/`; the globe needs a browser with WebGL.

Test and lint commands are listed in `AGENTS.md`. To try the app without Ollama, set `LLM_PROVIDER=fake` in `.env`.

## Continuous integration
Every push runs `.github/workflows/ci.yml` on GitHub Actions. It has two jobs, each capped at 5 minutes:

- `backend` — `ruff`, `mypy` and `pytest` for `backend/` and `mcp-servers/satellite-ops/`
- `frontend` — `eslint`, `tsc --noEmit`, `vitest` and `next build`

Merge a pull request only when both jobs are green.
