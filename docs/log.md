# Daily log

Three lines per working day: done, next, blocked.

## 2026-11-15
- Done: Phase 1 plan, Sprint 1 issues, base docs and conventions. E1.1 project skeleton (#1): Compose stack, `/health`, placeholder MCP server, app shell.
- Done: E1.2 continuous integration (#2): workflow green on GitHub in under 1 minute; a deliberate lint error fails the run.
- Done: E1.3 LLM provider and structured-output spike (#3): Qwen3 4B gave 10 of 10 schema-valid specs at 1.7 s each; bounding boxes are unreliable, so they come from the operator. See `docs/decisions/001-structured-output.md`.
- Done: E1.4 satellite models, migrations and seed data (#4): `satellites` table, Alembic, idempotent seed from `data/satellite_profiles/fleet.json`; Compose migrates and seeds on start; CI runs the integration tests against a Postgres service.
- Done: E1.5 simulation engine (#5): pure `position`, `in_footprint` and resource rules, sim clock and constants; 98% unit coverage of `simulation/`.
- Done: E1.6 fleet API (#6): `GET /fleet` and `GET /fleet/{id}` with positions from the engine, `?at=` for replay, `simulated: true` on every response. Sprint 1 is complete.
- Next: Sprint 2, starting with E2.1; enable branch protection on `master` for E1.2.
- Blocked: branch protection is unavailable on a private repository on the GitHub Free plan; needs a public repository or GitHub Pro.

## 2026-11-16
- Done: E2.1 globe spike (#14): CesiumJS with Resium renders a graphite globe on Overview from a local Natural Earth outline; no token, no requests off `localhost`, no console output in dev or production. Fallback not needed. See `docs/decisions/002-globe.md`.
- Done: E2.2 TypeScript orbit formula with parity test (#15): `frontend/src/lib/orbit.ts` ports the engine; `data/fixtures/orbit_parity.json` (from `scripts.orbit_parity`) is checked by a backend unit test and a Vitest test, including the ±180° wrap.
- Done: #16 fleet panel and link status (listed as E2.5; E2.3 depends on it): typed API client, Zustand fleet store with a 5 s refresh, `ui/` primitives (`Panel`, `KeyValue`, `Meter`, `StatusMark`, `ProvenanceTag`), fleet list, satellite inspector and top-bar link status.
- Done: E2.3 satellites and orbit lines on the globe (#17): markers, callsign labels and orbit lines computed per frame with `lib/orbit.ts`, selection shared with the fleet panel, Simulated tag. Continuous rendering replaces render-on-demand.
- Done: E2.4 sim clock controls (#18): `GET /sim/clock`, a Zustand sim clock store (live, play, pause, speed) tested on a fake clock, the top-bar control with space-bar toggle, and the globe now reads sim time from the store.
- Done: Sprint 2 is complete (E2.1 to E2.5).
- Done: E3.1 hotspots and FIRMS (#25): `hotspots` table and migration, FIRMS adapter, 40 synthetic incidents, hotspot service with synthetic fallback and a 15-minute refetch window, seeded at startup.
- Done: E3.2 pass finder (#26): pure `simulation/pass_finder.py` (merges consecutive in-footprint steps; 4 satellites x 50 hotspots x 24 h in about 0.1 s), `services/passes.py`, `POST /internal/passes`.
- Done: E3.3 MCP server with 5 tools (#27): `list_satellites`, `get_satellite_status`, `get_hotspots`, `find_passes`, `simulate_observation` with typed schemas and clear tool errors; backend `simulation/observation.py` and `POST /internal/observations` (a preview in Sprint 3). `get_hotspots` needs `GET /hotspots` from E3.5.
- Done: E3.5 part 1 (#29): backend `GET /hotspots` (refreshes a region, source-pure answers, 422 on a bad `bbox`); the MCP `get_hotspots` tool now works end to end. The frontend globe markers are still to do.
- Done: E3.4 backend MCP client (#28): `app/mcp/client.py` (10 s timeout, one retry on a refused connection, typed errors, every call recorded through `record_call`, `langchain_tools()`), `mcp` in `GET /health`, `scripts/mcp_smoke.py`, and an in-process client-to-server-to-backend integration test. The server code now runs under mcp 1.x and 2.x.
- Done: E3.5 frontend (#29): hotspot markers on the globe (6 px outlined squares in `signal-fire`), a hotspot store refreshed every 60 s, a hotspot inspector with the source tag, the "N assets · N hotspots" count line, and shared selection (a hotspot clears the satellite and the reverse). Screenshots in `docs/screenshots/e3-5-hotspot-markers/`.
- Issue: the first design asked for the whole world in one request; FIRMS answered with 25,445 rows and the 200 returned were all saturated at 367 K, so the map showed arbitrary fires. Fixed by asking for the eight watched regions separately (`lib/regions.ts`). See `docs/troubleshootings.md`.
- Issue: Turbopack served stale CSS and threw `--globe-hotspot is not defined` after the branch switch. Fixed by saving a trivial edit to `globals.css` (same as the E2.3 entry).
- Done: Sprint 3 is complete (E3.1 to E3.5).
- Done: E4.1 mission model and lifecycle (#38): `missions` table and migration, `MissionStatus`, `Assignment`, `MissionPlan`, `SafetyIssue`, `SafetyReport`, `MissionCreate` and `MissionRead` schemas, and the pure transition table in `services/mission_states.py` (all 49 status pairs tested).
- Issue: the contract's `missions` table had nowhere to keep the operator's `region_bbox` and `priority` while a mission is still a draft, because `spec` only exists after the Commander runs. Fixed by adding `region_bbox` and `priority` columns (contract updated). This also closes the priority open point in `docs/decisions/001-structured-output.md`.
- Done: E4.2 safety checks and greedy fallback planner (#39): `agents/safety.py` (`validate_plan`, five issue codes, battery and storage projected over each satellite's whole sequence), `agents/greedy_planner.py`, and `MAX_PLAN_ASSIGNMENTS = 12` in the constants. 300 generated scenarios check that every greedy plan passes the safety check.
- Issue: the issue says "projected battery would fall to the minimum or below", but the engine only needs the battery above the minimum before a capture, so a plan could pass safety and still fail later. Fixed by checking the battery after each capture, which is stricter; documented in the contract.
- Done: E4.3 LangGraph workflow skeleton (#40): `orchestration/` (state, graph with stub nodes, Postgres checkpointer), `services/mission_runner.py` (`start`, `resume`, `recover`), startup recovery in `main.py`, `error` column on `missions` (migration `0004`). A mission pauses at `awaiting_approval`, survives a rebuilt app, and approve or reject ends it as `completed` or `rejected`.
- Issue: the `missions` table had nowhere to record why a mission failed, and the issue asks for the error to be recorded. Fixed by adding a nullable `error` column and `MissionRead.error` (contract updated).
- Issue: the checkpointer needs `psycopg`, which refuses the default event loop on Windows (`ProactorEventLoop`), so the async tests hung for 10 s and failed locally. Fixed with a `pytest_asyncio_loop_factories` hook in `tests/conftest.py`. See `docs/troubleshootings.md`.
- Issue: the issue recovers only missions left in `planning`, but a crash after approval leaves a mission in `executing` with the same problem. Fixed by continuing both, and re-sending the saved decision if the graph never received it.
- Next: E4.4 Commander and Planner agents with MCP tools (#41).
- Blocked: branch protection on `master`, as above.

## 2026-11-17
- Done: E4.4 Commander and Planner agents (#41): `agents/commander.py` (one call for the sensors, region and priority copied from the operator), `agents/facts.py` (facts through `get_hotspots`, `list_satellites`, `find_passes` only), `agents/planner.py` (at most 30 numbered candidate passes, the model picks numbers, `validate_plan` gates, one retry, then the greedy plan), `agents/nodes.py` (real parse, plan and safety nodes in the graph). `planner_eval`: 10 of 10 objectives planned by the LLM, average 5.8 s. See `docs/decisions/004-planner.md`.
- Issue: the safety step must check the plan against the passes the planner saw. Fetching them again would drift, because a pass already under way starts at the search window's start, so a later search reports a different start time. Fixed by keeping the facts in the graph state (`facts`).
- Issue: a failed mission needs a message an operator can read, not `Type: message`. Fixed with `MissionFailedError` for planned failures ("no pass in this region", "no safe plan"); other exceptions keep their type name.
- Issue: the planner spike (tool calling, thinking mode) was only partly run because the laptop overheated, and the ticket's note asks for 10 runs each. Moved the rest to E5.5 (#56); the note states the partial numbers and says so. See `docs/troubleshootings.md`.
- Done: E4.5 Mission API (#42): `POST /missions` (202, planning continues in the background), `GET /missions` (newest first), `GET /missions/{id}`, `POST /missions/{id}/decision`; `services/missions.py`, `MissionDecision` and `MissionList` schemas, 404, 409 and 422 in the common shape. `MissionRunner.prepare()` creates the checkpoint tables at startup.
- Issue: the first API test hung. LangGraph creates its tables with `CREATE INDEX CONCURRENTLY`, which waits for every open transaction in the database, and the test's shared session had one open. Fixed by creating the tables at startup (`prepare()`) and in the test fixture before any session opens a transaction. See `docs/troubleshootings.md`.
- Issue: preparing the checkpointer at startup made every test that builds the app wait 10 s for a database that is not there, and would slow a real start the same way. Fixed by running `prepare()` and `recover()` in a background task that startup does not await (`app.state.recovery_task`); a test checks that startup stays under 3 s without a database.
- Next: E4.6 Mission Control page (#43).
- Blocked: branch protection on `master`, as above.
