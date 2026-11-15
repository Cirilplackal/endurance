# ENDURANCE

An autonomous space mission orchestration platform. AI agents coordinate a fleet of
simulated satellites to detect and monitor wildfires, under human supervision.

> ENDURANCE is a simulation and decision-support system. All satellite positions,
> telemetry and observations are simulated. It does not control real spacecraft.

## Status
Phase 1 is in progress. See `docs/plan.md` for scope and sprints, and the
[issues](../../issues) for current work.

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

## Setup
Needs Docker, Node.js 26 (`.nvmrc`) with pnpm, uv, and Ollama running on the host.

1. Copy `.env.example` to `.env`.
2. Start Postgres, the backend and the MCP server: `docker compose up --build`. The backend migrates the database and seeds the four satellites on every start.
3. Check the stack: `curl http://localhost:8000/health` returns `{"db":"ok","ollama":"ok"}`.
4. Start the frontend: `pnpm --dir frontend install`, then `pnpm --dir frontend dev`, and open `http://localhost:3000`.

Test and lint commands are listed in `AGENTS.md`.

## Continuous integration
Every push runs `.github/workflows/ci.yml` on GitHub Actions. It has two jobs, each capped at 5 minutes:

- `backend` — `ruff`, `mypy` and `pytest` for `backend/` and `mcp-servers/satellite-ops/`
- `frontend` — `eslint`, `tsc --noEmit`, `vitest` and `next build`

Merge a pull request only when both jobs are green.
