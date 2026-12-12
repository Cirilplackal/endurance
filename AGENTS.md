# ENDURANCE — agent instructions

ENDURANCE is a local-first mission orchestration platform: AI agents coordinate a
simulated satellite fleet to investigate wildfires under human supervision.
It is a simulation and decision-support system. It never controls real spacecraft.

Read before changing anything:
- `docs/contracts.md` — tables, API routes, MCP tools, schemas. Update it in the same change if you alter a contract.
- `docs/design-system.md` — the only source for colours, type, spacing and components.
- `docs/plan.md` — Phase 1 scope and sprint order.

## Stack and versions
- Frontend: Node.js 26 LTS, Next.js 16 (App Router), TypeScript, Tailwind CSS 4, Radix Primitives (unstyled), Zustand, CesiumJS + Resium. Package manager: `pnpm` only.
- Backend: Python (exact version pinned in `.python-version`), FastAPI, Pydantic, SQLAlchemy, Alembic. Package manager: `uv` only.
- Agents: LangGraph, LangChain (`ChatOllama`, `langchain-mcp-adapters`), Ollama with `qwen3:4b`.
- MCP: official Python MCP SDK, Streamable HTTP.
- Data: PostgreSQL. Infra: Docker Compose. Ollama runs on the host.
- Use the latest LTS or stable release of every tool unless an issue says otherwise.

## Hard rules
1. An LLM is never the only authority for safety or resource checks. Those are deterministic Python.
2. Simulated data is always labelled as simulated (`"simulated": true` in APIs, a "Simulated" tag in the UI).
3. External data keeps its `source` and `retrieved_at`.
4. PostgreSQL is the source of truth for operational state.
5. Agents reach the outside world only through MCP tools.
6. The app must run fully offline on synthetic data. Tests never use the network.
7. No paid service may become mandatory.

## Folder structure
```
backend/app/
  main.py          app factory, router registration
  core/            config, logging, errors, db session
  models/          SQLAlchemy tables
  schemas/         Pydantic request, response and agent schemas
  api/             routers only
  services/        business logic called by routers
  simulation/      engine, clock, pass_finder, constants (pure, no I/O)
  geospatial/      FIRMS adapter, synthetic fallback
  llm/             provider wrapper, prompts/
  agents/          commander, planner, safety
  orchestration/   LangGraph graph, state, checkpointer
  mcp/             MCP client used by the agents
backend/migrations/   Alembic environment and versions/
backend/scripts/   seed, llm_spike, orbit_parity, mcp_smoke, planner_eval, planner_spike
backend/tests/     unit/, integration/, e2e/, llm/
mcp-servers/satellite-ops/   server.py, tools/, tests/
frontend/scripts/  copy-static-assets (Cesium assets and map data into public/)
frontend/src/      app/, components/{ui,layout,globe,fleet,hotspots,missions,captures}/, lib/, stores/, hooks/, types/
data/              satellite_profiles/, synthetic_incidents/, geographic/, fixtures/
docs/              contracts, design-system, plan, log, decisions/
```
- Dependencies point one way: `api` → `services` → `models`, `simulation`, `geospatial`. Routers hold no business logic.
- `simulation/` is pure: no database, network or LLM calls.
- The MCP server is a thin adapter over the backend API. It has no database access and no simulation code.
- No shadcn/ui or other pre-styled component kit. Hand-write simple components in `components/ui/` with our tokens; use Radix Primitives only for dialog, select, tooltip and toast.
- Group frontend components by feature. No `utils` or `helpers` folders; use `core/` or `lib/` with a specific file name.
- Naming: `snake_case.py`, `kebab-case.tsx`, `PascalCase` for components and classes.
- A new top-level folder needs a note in `docs/decisions/`.

## Comments
- File header: one to three lines on what the file is for.
- One-line docstring (Python) or TSDoc (TypeScript) on every public function, class, component and hook.
- Always state units: degrees, minutes, percent, kilometres.
- Inline comments explain why, not what. Use numbered step comments in longer functions.
- No comments that restate the code, no commented-out code, no long paragraphs. A `TODO` carries an issue number.

## Tests
- Mirror the source path: `app/simulation/engine.py` → `tests/unit/simulation/test_engine.py`.
- `unit/` touches nothing external. `integration/` uses real Postgres and the MCP server with a fake LLM. `e2e/` runs a whole mission on synthetic data. `llm/` needs Ollama and runs on demand (`-m llm`).
- Names state the behaviour: `test_capture_blocked_when_storage_full`. One behaviour per test.
- Shared setup lives in `conftest.py` and `factories.py`. Pass explicit sim times; never use the real clock or random values.
- Frontend unit tests (Vitest) sit beside their file; Playwright tests live in `frontend/e2e/`.
- Every acceptance criterion in an issue maps to at least one test.
- Coverage: 90% for `simulation/` and safety checks, 70% for the backend overall.

## Workflow
- One issue per branch, named after its ID, for example `e1-5-sim-engine`.
- Write tests with the code. Run lint, type checks and tests before finishing.
- A task is done when its acceptance criteria pass and CI is green.
- Never commit secrets. Add new variables to `.env.example`.
- Record bottlenecks as you meet them. A problem tied to the ticket gets a line in that day's `docs/log.md` entry ("Issue: ... Fixed by: ..."). A problem about tooling, the environment or a library limit, or anything not tied to the current work, goes in `docs/troubleshootings.md` with symptom, cause, fix and lesson.
- Pull requests for visible features include a "Proof" section with screenshots; backend-only work shows real output instead.
- Keep `README.md` in sync. Update it in the same pull request whenever a change affects setup, commands, the stack, a visible feature, an API route, the fleet or sprint status. Internal refactors and test-only changes need no README edit.

## Commands
Run from the repository root unless a directory is given. Copy `.env.example` to `.env` first.

| Task | Command |
|---|---|
| Start Postgres, backend and MCP server | `docker compose up --build` |
| Stop the stack (add `-v` to drop the database) | `docker compose down` |
| Check the stack | `curl http://localhost:8000/health` |
| Start the frontend at `localhost:3000` | `pnpm --dir frontend install` then `pnpm --dir frontend dev` |
| Migrate and seed a database by hand (Compose does both on start) | `cd backend` then `uv run alembic upgrade head`, `uv run python -m scripts.seed` |
| New migration after a model change | `cd backend` then `uv run alembic revision --autogenerate -m "<what changed>"` |
| Backend tests (integration tests need Postgres; set `TEST_DATABASE_URL` if it is not on `localhost:5432`) | `cd backend` then `uv run pytest` |
| Backend lint, format check, types | `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy app scripts tests` |
| Backend tests that need Ollama | `cd backend` then `uv run pytest -m llm` |
| Backend end-to-end tests only (whole missions on synthetic data, network blocked; part of `uv run pytest` and CI) | `cd backend` then `uv run pytest tests/e2e` |
| Regenerate the orbit parity fixture after changing the orbit formula or fleet | `cd backend` then `uv run python -m scripts.orbit_parity` |
| Call all 5 MCP tools against the running stack and print pass or fail for each | `cd backend` then `uv run python -m scripts.mcp_smoke` |
| Structured-output spike (needs Ollama) | `cd backend` then `uv run python -m scripts.llm_spike` |
| Plan 10 objectives on synthetic data with the real model; prints the valid-plan rate, the LLM and fallback rates and the average latency (needs Ollama) | `cd backend` then `uv run python -m scripts.planner_eval` |
| Planner spike: fixed tool order against model-driven calling, thinking on and off (needs Ollama and the stack) | `cd backend` then `uv run python -m scripts.planner_spike` |
| MCP server tests and checks | `cd mcp-servers/satellite-ops` then `uv run pytest`, `uv run ruff check .`, `uv run mypy server.py tests` |
| Copy the globe's static files into `frontend/public/` (`dev` and `build` do it first) | `pnpm --dir frontend assets` |
| Frontend checks | `cd frontend` then `pnpm lint`, `pnpm typecheck`, `pnpm test`, `pnpm build` |
| Record the demo video (stack on an empty database and frontend running, installed Chrome) | `cd frontend` then `node scripts/record-demo.mjs <out.mp4> "<region>" "<objective>"` |
| Production build served at `localhost:3000`, for a demo without the development badge | `cd frontend` then `pnpm build`, `pnpm start` |
| Browser test of the mission flow, before a demo (start the stack with `LLM_PROVIDER=fake` first; `PLAYWRIGHT_CHANNEL=chrome` uses an installed Chrome, otherwise run `pnpm exec playwright install chromium` once) | `cd frontend` then `pnpm test:e2e` |

Ollama is not part of Compose. Start it on the host (`ollama serve`) and pull the model once with `ollama pull qwen3:4b`. To run without it, set `LLM_PROVIDER=fake` in `.env`: the agents get fixed, sensible answers and the whole flow works offline.
