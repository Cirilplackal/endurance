# ENDURANCE

A local-first mission orchestration platform: AI agents coordinate a fleet of simulated satellites
to investigate wildfires, under human supervision. You write an objective, the agents plan it, you
approve or reject the plan, the simulated satellites carry it out, and you get a report with every
figure traceable to its source.

> ENDURANCE is a simulation and decision-support system. **All satellite positions, telemetry and
> observations are simulated**, and it does not control real spacecraft. The one real data source is
> **NASA FIRMS** (VIIRS NOAA-21 active fire detections), used only when you add a free key; without
> one the fires are synthetic too and labelled so.

![The globe with four satellites, their orbits and the watched fire regions](docs/screenshots/readme/globe.jpg)

![Mission control: a plan waiting for approval](docs/screenshots/readme/mission-control.jpg)

![The report of a completed mission](docs/screenshots/readme/report.jpg)

**Watch one mission in two minutes:** [synthetic data](docs/demo/endurance-demo-synthetic.mp4) or [live NASA FIRMS data](docs/demo/endurance-demo-firms.mp4). The script is in [`docs/demo.md`](docs/demo.md).

## What it does
- **Globe:** four satellites on their orbits, fire hotspots, sensor footprints, a sim clock with
  speeds and replay of a mission's captures.
- **Missions:** an objective, a region and a priority; a live timeline; the plan with its safety
  check; "Approve plan" or "Reject" with a note.
- **Three agent roles** in a LangGraph graph (Commander, Planner, Safety) that use five MCP tools. The
  safety check is plain Python, never the model.
- **Captures:** a table and inspector with each sensor's reading and units.
- **Report:** targets with a combined confidence, satellites used, skipped captures with reasons,
  and a short narrative written by the model from those figures only.
- **Audit trail:** every agent step, tool call, decision, status change and error.
- **Offline:** synthetic hotspots, a local globe and a local model. No paid service.

## Architecture

```mermaid
flowchart LR
    ui["Next.js frontend<br/>localhost:3000"] -- "REST and live events" --> api["FastAPI backend<br/>LangGraph agents"]
    api -- "MCP" --> mcp["satellite-ops<br/>MCP server"]
    mcp -- "backend API" --> api
    api --> db[("PostgreSQL")]
    api --> ollama["Ollama on the host<br/>qwen3:4b"]
    api -. "optional" .-> firms["NASA FIRMS"]
```

The components, the data flow, the agent workflow and where each hard rule is enforced are in
[`docs/architecture.md`](docs/architecture.md).

## Quick start
You need Docker, Node.js 26 (`.nvmrc`) with pnpm, and [Ollama](https://ollama.com) on the host.
[uv](https://docs.astral.sh/uv/) is needed only to run the backend tests and scripts.

1. Copy `.env.example` to `.env`. If another PostgreSQL already uses port 5432 on your machine, set
   `POSTGRES_PORT` to a free port.
2. Start Ollama, unless it already runs:

   ```bash
   ollama serve
   ```

3. Get the model, once (about 2.5 GB):

   ```bash
   ollama pull qwen3:4b
   ```

4. Start Postgres, the backend and the MCP server. The backend migrates the database and seeds the
   four satellites and 40 synthetic fires on start:

   ```bash
   docker compose up --build
   ```

5. In a second terminal, check the stack. It should answer
   `{"db":"ok","ollama":"ok","mcp":"ok"}`:

   ```bash
   curl http://localhost:8000/health
   ```

6. Install and start the frontend, then open `http://localhost:3000`:

   ```bash
   pnpm --dir frontend install
   ```

   ```bash
   pnpm --dir frontend dev
   ```

No model? Set `LLM_PROVIDER=fake` in `.env` before step 4: the agents give fixed, sensible answers
and the whole flow works.

Stop the stack with `docker compose down`; add `-v` to drop the database and start fresh.

## One mission, start to finish
1. Open **Missions** (the second icon in the rail).
2. Write an objective, for example "Check the fires in northern California with thermal and optical
   looks.", keep the region "Northern California" and press **Create mission**.
3. The timeline shows the agents at work. With the local model this takes under a minute on a
   laptop.
4. Read the plan: which satellite looks at which fire, when, and why. It is tagged "Generated" when
   the model chose it and "Rule-based" when the fallback planner did. The safety check is below it.
5. Press **Approve plan** (or **Reject**, with a note). Captures appear on the globe and in the
   table as they are stored.
6. Press **Replay** over the globe to watch the captures again, and select a row to inspect one.
7. Read the **Report**, then the **Audit trail**; press a time there to see that event's details.

## Hard rules
1. A model is never the only authority for safety or resource checks; those are plain Python.
2. Simulated data is always labelled as simulated.
3. External data keeps its `source` and `retrieved_at`.
4. PostgreSQL is the source of truth for operational state.
5. Agents reach the outside world only through MCP tools.
6. The app runs fully offline on synthetic data, and tests never use the network.
7. No paid service is mandatory.

## Known limits
- **Storage is never freed.** Each capture fills a satellite a little more, and nothing downlinks,
  so after enough missions every satellite is full and new missions fail with "No safe plan
  exists". Drop the database (`docker compose down -v`) to start again.
- **The safety check does not see other missions' captures.** A satellite may not capture the same
  fire twice within 30 simulated minutes. A plan can include such a capture; execution then skips it
  and says why, and a mission repeated in one region minutes later can fail with "No capture
  succeeded".
- **The report's words can be wrong even though its figures cannot.** The model has once named the
  wrong reason for a skipped capture. The tables are the authority.
- **No authentication.** It is meant for one operator on one machine. Compose publishes its ports on
  all interfaces with the example password, so do not run it on a network you do not trust.
- **One backend process.** Live events are held in memory.
- **`"ollama": "ok"` means Ollama answers**, not that the model has been pulled.
- **Fires in one area overlap** on the globe, so observed (filled) squares can be hard to pick out.
- **Not finished:** the planner spike on tool calling and thinking mode (E5.5) is held for sprint 7.

What comes next, in order, is in [`docs/backlog.md`](docs/backlog.md).

## Tests and checks
Run the backend ones in `backend/`, the frontend ones in `frontend/`. Integration tests need
Postgres; set `TEST_DATABASE_URL` if it is not on `localhost:5432`.

| Task | Command |
|---|---|
| Backend tests, end-to-end included | `uv run pytest` |
| Backend lint, format check, types | `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy app scripts tests` |
| Frontend checks | `pnpm lint`, `pnpm typecheck`, `pnpm test`, `pnpm build` |
| Browser test of the mission flow (stack started with `LLM_PROVIDER=fake`) | `pnpm test:e2e` |

The full list is in [`AGENTS.md`](AGENTS.md). Every push runs `.github/workflows/ci.yml`: a
`backend` job (`ruff`, `mypy`, `pytest` for the backend and the MCP server) and a `frontend` job
(`eslint`, `tsc`, `vitest`, `next build`). Merge only when both are green.

## Stack
Next.js 16 on Node.js 26 LTS, TypeScript, Tailwind CSS 4, Radix Primitives, Zustand, CesiumJS with
Resium · Python 3.14, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL 18 · LangGraph, LangChain,
Ollama (`qwen3:4b`) · MCP Python SDK · Docker Compose.

## Repository
```
backend/
  app/            api, services, models, schemas, simulation, geospatial,
                  agents, orchestration, llm, mcp, core
  migrations/     Alembic
  scripts/        seed and spike or evaluation scripts
  tests/          unit, integration, e2e, llm
mcp-servers/
  satellite-ops/  the MCP server and its five tools
frontend/
  src/            app, components, hooks, lib, stores, types
  e2e/            Playwright test
  scripts/        copies the globe's static files
data/             satellite profiles, synthetic incidents, land outline, fixtures
docs/             contracts, design system, architecture, plan, log, decisions, screenshots
```

## Fleet
| Satellite | Capability |
|---|---|
| ORION (ORN-01) | Optical imaging |
| TARS (TRS-02) | Radar (SAR) |
| PEGASUS (PGS-03) | Thermal imaging |
| OBLIVION (OBL-04) | Weather |

## Status
Phase 1 is complete. Scope and sprint goals are in [`docs/plan.md`](docs/plan.md).

| Sprint | Goal | Status |
|---|---|---|
| 1 — Foundation and fleet simulation | The stack runs and the fleet is simulated | Done |
| 2 — Globe and fleet view | Satellites orbit a 3D globe | Done |
| 3 — MCP and wildfire data | Agent tools and wildfire hotspots | Done |
| 4 — Mission, agents and approval | Agents plan a mission and wait for approval | Done |
| 5 — Execution and capture view | Approved missions execute; captures are shown live | Done, except the planner spike (E5.5) |
| 6 — Report, audit and demo | Mission report, audit trail and demo | Done |
| 7 — Planner spike and hardening | The held planner spike (E5.5) | Planned |

## Documentation
- [`docs/architecture.md`](docs/architecture.md): components, data flow, agent workflow, hard rules
- [`docs/contracts.md`](docs/contracts.md): data model, API, MCP tools, events
- [`docs/design-system.md`](docs/design-system.md): UI design system
- [`docs/plan.md`](docs/plan.md): Phase 1 plan and its finish points, with proof
- [`docs/demo.md`](docs/demo.md) and [`docs/backlog.md`](docs/backlog.md): the demo, and what is next
- [`docs/decisions/`](docs/decisions/): one note per spike or structural choice
- [`docs/log.md`](docs/log.md) and [`docs/troubleshootings.md`](docs/troubleshootings.md): what
  happened, what broke and how it was fixed
- [`AGENTS.md`](AGENTS.md): conventions for contributors and AI coding agents
