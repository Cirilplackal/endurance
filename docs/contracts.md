# Contracts

The fixed interfaces for Phase 1. Code is built to this file. If a contract has to
change, change this file in the same pull request.

Conventions: angles in degrees, sim time in minutes since the sim epoch, percentages
as 0–100, timestamps in UTC (ISO 8601). Every simulated record carries `simulated: true`.

## 1. Simulation constants

| Constant | Value | Meaning |
|---|---|---|
| `EARTH_ROTATION_DEG_PER_MIN` | 0.25 | 360° per 24 h |
| `FOOTPRINT_RADIUS_DEG` | 8 | Default sensor footprint, angular radius |
| `CAPTURE_BATTERY_COST_PCT` | 3 | Battery used per capture |
| `CAPTURE_STORAGE_COST_PCT` | 5 | Storage used per capture |
| `RECHARGE_PCT_PER_MIN` | 0.04 | Battery recharge rate |
| `MIN_BATTERY_PCT` | 10 | No capture at or below this level |
| `CAPTURE_COOLDOWN_MIN` | 30 | Per satellite and hotspot |
| `MAX_PLAN_ASSIGNMENTS` | 12 | Most assignments in one mission plan |
| `PASS_SEARCH_STEP_MIN` | 0.5 | Pass finder time step |
| `PASS_SEARCH_WINDOW_MIN` | 1440 | Pass finder window (24 simulated hours) |
| `MAX_CANDIDATE_PASSES` | 30 | Candidate passes shown to the planner model (`agents/planner.py`) |
| `PLAN_WINDOW_MIN` | 1440 | Minutes the planner asks `find_passes` to look ahead (`agents/facts.py`) |

| `SIM_EPOCH` | 2026-01-01T00:00:00Z | Sim time 0 |

Defined once in `backend/app/simulation/constants.py`.

Position model: circular orbit defined by inclination `i`, RAAN, period `T` and phase.
Ground longitude subtracts Earth rotation. At sim time `t` (minutes), with
`u = phase + 2π·t / T`:

- `lat = asin(sin i · sin u)`
- `lon = RAAN + atan2(cos i · sin u, cos u) − 0.25·t`, wrapped into [−180, 180)

A point is in the footprint when its great-circle angle from that position is at most
`footprint_radius_deg`. See `backend/app/simulation/engine.py`. The frontend ports the formula in
`frontend/src/lib/orbit.ts`; both are checked against `data/fixtures/orbit_parity.json`.

Resources: a capture needs battery above `MIN_BATTERY_PCT` and storage below 100; it
costs the amounts above, and both values stay within 0–100.

Sim clock: `sim minutes = (real UTC seconds since SIM_EPOCH) × SIM_SPEED`, so sim time
depends only on the real instant and survives a restart. The simulated timestamp of
sim minute `t` is `SIM_EPOCH + t minutes`. See `backend/app/simulation/clock.py`.

## 2. Fleet seed

| ID | Name | Callsign | Capability | Sensor | Inclination | RAAN | Period | Phase |
|---|---|---|---|---|---|---|---|---|
| 1 | ORION | ORN-01 | Optical imaging | `optical` | 65 | 0 | 95 | 0 |
| 2 | TARS | TRS-02 | Radar (SAR) | `radar` | 72 | 45 | 98 | 1.6 |
| 3 | PEGASUS | PGS-03 | Thermal imaging | `thermal` | 60 | 90 | 92 | 3.1 |
| 4 | OBLIVION | OBL-04 | Weather | `weather` | 78 | 135 | 101 | 4.7 |

All start at 100% battery, 0% storage, status `available`.

Profiles live in `data/satellite_profiles/fleet.json`, which also sets `altitude_km`
(526, 670, 380, 813: the circular-orbit altitude for each period) and
`footprint_radius_deg` (8). `scripts/seed.py` upserts by `id`: a re-run refreshes the
profile columns and leaves `status`, `battery_pct` and `storage_pct` untouched.

## 3. Enums

- `sensor_type`: `optical`, `radar`, `thermal`, `weather`
- `satellite_status`: `available`, `tasked`, `offline`
- `mission_status`: `draft`, `planning`, `awaiting_approval`, `executing`, `completed`, `rejected`, `failed`
- `hotspot_source`: `firms`, `synthetic`
- `audit_kind`: `agent_step`, `tool_call`, `human_decision`, `state_change`, `error`

Allowed mission transitions: `draft → planning → awaiting_approval → executing → completed`;
`awaiting_approval → rejected`; any active state `→ failed`.

## 4. Tables

### `satellites`
`id`, `name`, `callsign`, `capability`, `sensor_type`, `status`, `inclination_deg`,
`raan_deg`, `period_min`, `phase_rad`, `altitude_km`, `footprint_radius_deg`,
`battery_pct`, `storage_pct`, `updated_at`

### `hotspots`
`id`, `lat`, `lon`, `brightness_k`, `confidence` (0–1), `detected_at`, `source`,
`retrieved_at`, `simulated`

Unique on `source`, `lat`, `lon` and `detected_at`. `brightness_k` is in kelvin. `source` is
`firms` (`simulated` false) or `synthetic` (`simulated` true).

Sources, in order: NASA FIRMS (VIIRS_NOAA21_NRT, last day) when `FIRMS_MAP_KEY` is set and the call
works; otherwise the synthetic incidents in `data/synthetic_incidents/incidents.geojson` (40
points, 5 in each of 8 regions). FIRMS confidence maps to 0-1: `low` 0.15, `nominal` 0.55,
`high` 0.9; a MODIS-style percent is divided by 100. A region is fetched from FIRMS at most
once every 15 minutes. The backend seeds the synthetic incidents at startup if the table is
empty. See `backend/app/geospatial/` and `backend/app/services/hotspots.py`.

### `missions`
`id`, `objective` (text), `status`, `region_bbox` (JSONB, `[west, south, east, north]`),
`priority`, `spec` (JSONB, `MissionSpec`), `plan` (JSONB, `MissionPlan`), `safety` (JSONB,
`SafetyReport`), `report` (JSONB), `decision_note`, `error`, `created_at`, `updated_at`

`status` is one of the seven mission statuses (section 3), stored as text with a CHECK and
defaulting to `draft`. `region_bbox` and `priority` are the operator's input, kept in their own
columns because `spec` only exists after the commander has run; the LLM never sets them.
`priority` is `low`, `normal` (default) or `high`. `spec`, `plan`, `safety` and `report` are
null until their step has run. `error` is null unless the mission failed; then it holds
`ExceptionType: message` (migration `0004`). Allowed status moves are enforced by
`backend/app/services/mission_states.py`; the database only checks the status values.

### `observations`
`id`, `mission_id`, `satellite_id`, `sensor_type`, `hotspot_id`, `captured_at_min`
(sim time), `footprint_lat`, `footprint_lon`, `reading` (JSONB), `confidence` (0–1),
`data_size_mb`, `simulated` (always true, a CHECK), `created_at`

Migration `0005`. `mission_id` references `missions` (deleted with its mission), `satellite_id`
and `hotspot_id` reference their tables. The table is **unique on `mission_id`, `satellite_id`,
`hotspot_id` and `captured_at_min`**: that is what makes executing a plan twice safe. An
observation is stored only by `POST /internal/observations` with a `mission_id`, in the same
transaction that charges the satellite (section 6).

`reading` by sensor: thermal `{ "brightness_k": float }`, optical
`{ "smoke_visible": bool, "resolution_m": float }`, radar `{ "burn_area_km2": float }`,
weather `{ "cloud_cover_pct": float, "wind_kph": float, "wind_dir_deg": float }`.

### `audit_events`
`id`, `mission_id`, `kind`, `actor` (agent name, tool name, `operator` or `system`), `summary`,
`payload` (JSONB, default `{}`), `created_at`

Migration `0006`. `mission_id` references `missions` (deleted with its mission); `kind` is one of
the `audit_kind` values with a CHECK; the index is on (`mission_id`, `id`). Rows are only added.
`created_at` is when the event happened, as the recorder saw it, not when the row was written. The
order of events is the order of `id`.

| `kind` | `actor` | `summary` | `payload` |
|---|---|---|---|
| `state_change` | `system` | `Status planning -> awaiting_approval` | `{ from, to }` |
| `agent_step` | `commander`, `planner`, `safety` or `executor` | `<node>: <what it produced>` | `{ step, summary, duration_ms, model, llm_calls, retry, fallback }` |
| `tool_call` | the tool name | `<tool>: <outcome> (<ms> ms)` | `{ tool, arguments, duration_ms, outcome, attempts, detail }` |
| `human_decision` | `operator` | `Approved the plan.` or `Rejected the plan. Note: ...` | `{ decision: "approve" \| "reject", note }` |
| `error` | `system` for a failed mission, `executor` for a skipped capture | the failure message or the skip reason | `{ scope: "mission" }` or `{ scope: "skipped_capture", satellite_id, hotspot_id, start_min }` |

For an `agent_step`, `model` is the provider and model name (null when the step made no model
call), `llm_calls` how many model calls the step made, `retry` whether it needed more than one,
and `fallback` whether a fallback was used (the greedy planner, or the report template).
`duration_ms` is the time since the previous step of the run. The nodes put these in
`MissionState.audit`, which the runner reads and records; each node replaces it.

LangGraph checkpoint tables (`checkpoints`, `checkpoint_blobs`, `checkpoint_writes`,
`checkpoint_migrations`) are created by the Postgres checkpointer on its first use, in the same
database. They are not Alembic-managed. The thread ID of a run is the mission ID.

## 5. Agent schemas

```python
class MissionSpec(BaseModel):
    objective: str
    region_bbox: tuple[float, float, float, float]  # west, south, east, north (deg)
    required_capabilities: list[SensorType]
    priority: Literal["low", "normal", "high"] = "normal"

class Assignment(BaseModel):
    satellite_id: int
    hotspot_id: int
    start_min: float          # sim time the pass begins
    reason: str               # one sentence

class MissionPlan(BaseModel):
    assignments: list[Assignment]
    summary: str
    planner: Literal["llm", "greedy_fallback"]

class SafetyIssue(BaseModel):
    code: Literal["capability_mismatch", "low_battery", "storage_full",
                  "satellite_unavailable", "no_pass"]
    assignment_index: int
    detail: str

class SafetyReport(BaseModel):
    passed: bool
    issues: list[SafetyIssue]

class MissionCreate(BaseModel):          # body of POST /missions
    objective: str                       # 1 to 2000 characters, not blank, trimmed
    region_bbox: tuple[float, float, float, float]
    priority: Literal["low", "normal", "high"] = "normal"

class MissionDecision(BaseModel):        # body of POST /missions/{id}/decision
    decision: Literal["approve", "reject"]
    note: str | None = None              # at most 2000 characters, trimmed, blank means None

class MissionRead(BaseModel):            # what the API returns
    id: int
    objective: str
    status: MissionStatus
    region_bbox: tuple[float, float, float, float]
    priority: Literal["low", "normal", "high"]
    spec: MissionSpec | None
    plan: MissionPlan | None
    safety: SafetyReport | None
    report: MissionReport | None   # stored as JSON; shape below
    decision_note: str | None
    error: str | None
    created_at: datetime
    updated_at: datetime
    simulated: Literal[True] = True
```

`MissionStatus` is `draft`, `planning`, `awaiting_approval`, `executing`, `completed`,
`rejected`, `failed`. An invalid move raises `InvalidTransitionError`, which the API maps to
HTTP 409 with code `invalid_transition`; `completed`, `rejected` and `failed` are final.
`MissionPlan` and `SafetyReport` are stored as plain JSON and read back without loss.

### Safety check and greedy planner

`validate_plan(spec, plan, satellites, passes) -> SafetyReport` in `backend/app/agents/safety.py`
is deterministic Python with no LLM, database or network. It reports every problem, each with
its `assignment_index` (the position in `plan.assignments`), ordered by index and then by code.
`passed` is true only if there are no issues.

| Code | Raised when |
|---|---|
| `capability_mismatch` | the satellite's sensor is not one of `spec.required_capabilities` |
| `satellite_unavailable` | the satellite is `offline` or `tasked`, or is not in the fleet |
| `no_pass` | no candidate pass for that satellite and hotspot starts within one search step (`PASS_SEARCH_STEP_MIN`) of `start_min` |
| `low_battery` | the projected battery after a capture is at or below `MIN_BATTERY_PCT` |
| `storage_full` | the projected storage after a capture is above `MAX_PCT` |

Battery and storage are projected over each satellite's whole sequence, in time order: every
capture costs `CAPTURE_BATTERY_COST_PCT` and `CAPTURE_STORAGE_COST_PCT`; the battery recharges
at `RECHARGE_PCT_PER_MIN` between captures, capped at `MAX_PCT`, and starts from the
satellite's current value (no recharge before its first capture). Storage is never freed.
The battery rule is stricter than the engine's `can_capture`, which only needs the battery
above the minimum before a capture: a plan that passes the safety check can always be executed.

`plan_greedy(spec, satellites, passes, hotspots) -> MissionPlan` in
`backend/app/agents/greedy_planner.py` is the rule-based fallback (`planner =
"greedy_fallback"`). For each hotspot, strongest first (`brightness_k`, then `confidence`, then
`id`), and each required capability, it takes the earliest pass (ties by satellite ID) that
keeps the whole plan valid under `validate_plan`, and stops at `MAX_PLAN_ASSIGNMENTS`. It never
raises; with no usable pass it returns an empty plan. The same inputs always give the same plan.

### Mission graph and runner

`backend/app/orchestration/graph.py` builds the LangGraph graph; every mission is one run of it:

```
commander_parse -> planner_allocate -> safety_validate -> await_approval -> execute -> commander_report
                                                              |
                                                       reject: end, no execute
```

`MissionState` (`orchestration/state.py`) is plain JSON: `mission_id`, `objective`, `region_bbox`,
`priority` (the operator's input), `spec`, `plan`, `safety`, `report` (each filled by its node),
`decision` (`{approved, note}`) and `error`. The five nodes other than `await_approval` come from
`GraphNodes`, whose defaults are stubs with fixed output. The app builds the real parse, plan,
safety, execute and report nodes with `agents/nodes.py` (see "Agents" below). `MissionState` also holds `facts`, the fleet, hotspots and passes the planner
used, which the safety step checks against, and `execution`, what the execute step did. `await_approval` calls LangGraph's `interrupt`
with `{mission_id, plan, safety}` and resumes with the operator's `Decision`.

`orchestration/checkpointer.py` (`MissionCheckpointer`) saves the state after every step with the
Postgres saver, over a `psycopg` pool on the app's own database (the asyncpg URL is turned into a
plain one). It connects on first use, so the app still starts without Postgres.

`services/mission_runner.py` (`MissionRunner`) keeps the `missions` row in step with the run:

| Call | Does |
|---|---|
| `start(mission_id)` | `draft -> planning` (under a row lock), then runs the graph in the background up to the pause |
| `resume(mission_id, "approve" \| "reject", note)` | `awaiting_approval -> executing` or `rejected` and stores `decision_note` first, so a second decision is refused with `invalid_transition` (409); then continues the run in the background |
| `prepare()` | at startup, in the background: connects the checkpointer and creates its tables |
| `recover()` | right after `prepare()`, continues every mission in `planning` or `executing` from its checkpoint (or starts it again if no checkpoint exists) |

Each node's `spec`, `plan`, `safety` or `report` is written to the row as soon as the node
finishes; the row becomes `awaiting_approval` when the graph pauses and `completed` when
`commander_report` ends. A node that raises, or returns an `error`, ends the mission as `failed`
with `error` set. Stopping the app cancels the runs in flight and changes no status, so
`recover()` continues them on the next start. Running a node twice after a crash is possible, so
the real nodes must be safe to repeat.

### Agents (Commander parse, Planner, safety step)

Everything an agent knows about the world comes from MCP tools; the agent modules import no
database, service, HTTP client or backend API (a test checks the imports).

- **`commander_parse`** (`agents/commander.py`): one structured call returns `required_capabilities`
  (`CapabilityChoice`). `objective`, `region_bbox` and `priority` are copied from the operator's
  request. A bad reply gets one retry with the problem stated; a second bad reply, or an
  unreachable model, fails the mission with a message.
- **`planner_allocate`** (`agents/facts.py`, `agents/planner.py`):
  1. `gather_facts` calls `get_hotspots`, `list_satellites` and `find_passes` (`window_min` =
     `PLAN_WINDOW_MIN`), in that order, from `McpClient.langchain_tools()`.
  2. `candidate_passes` keeps passes of available satellites with a required sensor, the earliest
     pass per satellite and hotspot, strongest fires first, at most `MAX_CANDIDATE_PASSES`, and
     the prompt numbers them from 1.
  3. One structured call returns `PlannerReply`: `picks` (`pass_number`, `reason`) and `summary`.
     Code turns each number into an `Assignment`, so the model never writes an ID or a time.
  4. The plan goes through `validate_plan`. A reply that is not valid JSON for the schema, names
     an unknown or repeated pass number, picks more than `MAX_PLAN_ASSIGNMENTS`, or fails the
     safety check is sent back once with the problem stated. After the second bad reply (or at
     once if the model cannot be reached) `plan_greedy` makes the plan. `MissionPlan.planner` is
     `llm` or `greedy_fallback` accordingly. A plan that fails `validate_plan` is never returned.
  5. If no candidate pass exists, or no safe plan exists at all, the mission becomes `failed`
     and `missions.error` says so (a `MissionFailedError`, shown as written; any other exception
     is recorded as `Type: message`).
- **`safety_validate`**: runs `validate_plan` again on the saved plan and facts; a failure ends the
  mission as `failed`.
- **`execute`** (`agents/nodes.py`): walks the plan in time order and calls the
  `simulate_observation` MCP tool for each assignment, with the mission ID; it uses no other
  route to the world. Execution is time-accelerated: each capture is recorded at its planned sim
  time and the run does not wait for the sim clock. A capture the backend refuses (offline, low
  battery, full storage, out of view, cooldown) is skipped and recorded; a tool that cannot be
  reached fails the mission. The result is `state.execution = { captured: [{satellite_id,
  hotspot_id, start_min, observation_id}], skipped: [{satellite_id, hotspot_id, start_min,
  reason}] }`. If nothing was captured the mission becomes `failed` (`No capture succeeded ...`
  with the first reason); otherwise it goes on to `completed`. Running the step again, as after a
  crash, is safe: stored captures come back as they are and nothing is charged twice.
- **`commander_report`** (`agents/report.py`, `schemas/report.py`): writes the mission report, in two
  parts. The agent modules import no database, so the stored captures arrive through a loader the
  app passes to `build_nodes` (`services/mission_report.py`); without one the node stays a stub that
  only counts, for tests.
  1. **Facts, in Python, no model.** From the plan, `state.execution`, the planner's facts and the
     stored captures: the counts, every target, the satellites used, every capture and every skipped
     capture with its reason (the `Error executing tool ...:` prefix of the MCP adapter is dropped).
  2. **Narrative, one structured call.** The model gets the facts as text and writes `summary` and at
     most four `follow_ups`. A reply that is invalid for the schema, or that contains a number that is
     not in the facts text (compared as values, so `42.40` and `42.4` are equal), is sent back once
     with the problem stated. After the second bad reply, or if the model cannot be reached, a
     fixed-wording template is written from the facts and the report says why. So no figure in the
     report comes from the model; what the number check cannot catch is a wrong cause in words, which
     is why the tables are the authority.

### `MissionReport` (stored in `missions.report`, sent in `report_ready`)

```
MissionReport:
  summary: str            # the narrative summary, repeated for readers that want one line
  observations: int       # stored captures; equals facts.captured
  skipped: int            # skipped captures; equals facts.skipped_count
  facts: ReportFacts
  narrative: ReportNarrative

ReportFacts:
  planned, captured, skipped_count: int
  targets:    [TargetFact]      # planned hotspots, plan order, each once
  satellites: [SatelliteFact]   # satellites the plan used, plan order
  captures:   [CaptureFact]     # stored captures, time order
  skipped:    [SkippedFact]     # planned captures not stored, each with its reason

TargetFact:     hotspot_id, lat, lon, source ("firms"|"synthetic"), retrieved_at (UTC),
                detection_confidence (0-1), captures (int), sensors [SensorType],
                confidence (0-1), provenance, confidence_provenance
SatelliteFact:  satellite_id, callsign, sensor_type, captures, skipped, provenance
CaptureFact:    observation_id, hotspot_id, callsign, sensor_type, captured_at_min, confidence, provenance
SkippedFact:    satellite_id, callsign, hotspot_id, start_min, reason, provenance
ReportNarrative: summary, follow_ups [str], source ("llm"|"template"), model (str|null),
                fallback_reason (str|null; set when source is "template")
provenance:     "real" | "simulated" | "generated"
```

`provenance` is on every fact. A FIRMS hotspot is `real` and a synthetic one `simulated`; captures,
satellites and skips are `simulated`. A target's `confidence_provenance` is `simulated` as soon as
a simulated capture is part of it, otherwise the record's own provenance. The narrative is
`generated` by definition (`source: "llm"`) or a `template`. Reports stored before E6.1 hold only
`summary`, `observations` and `skipped` (a list of `{satellite_id, hotspot_id, start_min, reason}`
in the stub).

**Confidence per hotspot** (`combine_confidence`): the detection confidence `d` and the confidence
`c_i` of each stored capture of that hotspot are treated as independent evidence that the fire is
there, so the chance that all are wrong is the product of the chances that each is wrong:

```
confidence = 1 - (1 - d) * (1 - c_1) * (1 - c_2) * ...      (rounded to 3 decimals)
```

With no capture it is `d`; a capture can only raise it; the order does not matter; inputs are
clamped to 0-1. The same inputs always give the same result.

**Satellite tasking** (`services/satellite_tasking.py`). Approving a plan, in the same transaction
that moves the mission to `executing`, marks the plan's `available` satellites `tasked`; offline
and already tasked ones are left alone. When the mission ends as `completed`, or `failed` after
executing, its tasked satellites return to `available`, unless another executing mission still
plans to use them. A tasked satellite is refused by the safety check, so two missions cannot book
the same one; a rejected mission never tasks any.

Prompts are in `backend/app/llm/prompts/` (`commander_parse.py`, `planner_choose.py`). The model
runs with thinking off (decision 004). Evaluate with `uv run python -m scripts.planner_eval`.

`MissionSpec` validation: `objective` is not empty; `region_bbox` longitudes are within
±180 and latitudes within ±90 with south < north (west may exceed east across the
antimeridian); `required_capabilities` has at least one entry. `region_bbox` is copied
from the operator's request, never taken from the LLM
(`docs/decisions/001-structured-output.md`).

## 6. REST API

Base URL `http://localhost:8000`. Errors use one shape:
`{ "error": { "code": str, "message": str } }`.

| Method and path | Purpose |
|---|---|
| `GET /health` | `{ "db": "ok"|"down", "ollama": "ok"|"down", "mcp": "ok"|"down" }`; always 200 |
| `GET /fleet` | All satellites with orbital elements, position, resources, `sim_time_min` |
| `GET /fleet/{id}` | One satellite; 404 if unknown |
| `GET /sim/clock` | `{ sim_time_min, speed, epoch, simulated }`: the backend sim clock |
| `GET /hotspots?bbox=w,s,e,n` | Refreshes a region and returns its hotspots, each with `source`, `retrieved_at` and `simulated`; without `bbox`, the stored hotspots |
| `POST /missions` | Body `{ objective, region_bbox, priority? }` (`priority` is `low`, `normal` by default, or `high`); stores the mission, starts planning in the background and returns **202** with the mission, already in `planning` |
| `GET /missions?limit=` | `{ "missions": [...] }`, newest first; `limit` 1 to 200, default 50 |
| `GET /missions/{id}` | Mission with spec, plan, safety, status, report and `error` |
| `POST /missions/{id}/decision` | Body `{ decision: "approve"|"reject", note? }`; returns the mission, `executing` after an approval and `rejected` after a rejection |
| `GET /missions/{id}/observations` | `{ "observations": [...] }`: the mission captures in time order (`captured_at_min`, then ID), each with `id`, `mission_id`, `satellite_id`, `callsign`, `sensor_type`, `hotspot_id`, `hotspot_lat`, `hotspot_lon`, `captured_at_min`, `footprint_lat`, `footprint_lon`, `reading`, `confidence`, `data_size_mb`, `simulated: true`, `created_at`. An empty list before the mission executes; 404 for an unknown mission |
| `GET /missions/{id}/events` | Server-sent events stream of the mission events (section 8); 404 for an unknown mission |
| `GET /missions/{id}/audit` | `{ "events": [...] }`: everything recorded about the mission in the order it happened (`id` order), each with `id`, `mission_id`, `kind`, `actor`, `summary`, `payload`, `created_at`. It waits for events recorded a moment earlier to be written, so a mission that just ended is complete. 404 for an unknown mission |

Mission routes. Every mission is a `MissionRead` (section 5), with `simulated: true`. Planning does
not hold up the answer to `POST /missions`: the client follows the status with
`GET /missions/{id}`, which moves from `planning` to `awaiting_approval` (or `failed`, with `error`).
`note` is trimmed, at most 2000 characters, and a blank note is stored as no note. Errors, all in
the common shape:

| Status | Code | When |
|---|---|---|
| 404 | `not_found` | the mission does not exist |
| 409 | `invalid_transition` | a decision on a mission that is not `awaiting_approval`, including a second decision |
| 422 | `validation_error` | an invalid body, `limit` or ID (blank objective, `region_bbox` out of range, unknown `decision`) |

`GET /health` checks the database with a query, Ollama through its model list, and the MCP
server through its `/health` route (on the host and port of `MCP_SATELLITE_OPS_URL`), each
with `HEALTH_TIMEOUT_S`. A stopped service reads `down`; the response is still 200.

`GET /fleet` and `GET /fleet/{id}` accept `?at=<sim minutes>` for tests and replay.
Without it they use the current sim time. `at` must be a finite number.

`GET /fleet` returns `{ "sim_time_min": float, "simulated": true, "satellites": [...] }`,
ordered by `id`. Each satellite carries every `satellites` column plus
`"position": { "lat_deg": float, "lon_deg": float }` and `"simulated": true`.
`GET /fleet/{id}` returns one such satellite with `sim_time_min` added. Battery and
storage are the stored values; `at` changes the position only.

`GET /sim/clock` returns `{ "sim_time_min": float, "speed": float, "epoch": iso8601, "simulated": true }`.
`speed` is simulated minutes per real second and `epoch` is sim time 0 (`SIM_EPOCH`). A client
can follow the clock without polling: `sim_time_min + (now − response time) × speed`.

`GET /hotspots` returns `{ "retrieved_at": iso8601 | null, "hotspots": [...] }`, at most 200, strongest
first (`brightness_k`, then `confidence`). Each hotspot has every `hotspots` column
(`id`, `lat`, `lon`, `brightness_k`, `confidence`, `detected_at`, `source`, `retrieved_at`,
`simulated`) plus `observed_at_min`: the sim minute of the earliest stored capture of that hotspot
from any mission, or null if it was never captured. The globe draws a hotspot filled once
`observed_at_min` is set, and during a replay once the display clock reaches it. With `bbox=west,south,east,north` (degrees, west may exceed east across the
antimeridian) the backend refreshes that region first: FIRMS if a key is set and the call works
(at most once per region every 15 minutes), otherwise the synthetic incidents. It then returns
only hotspots from the source it used, so real and synthetic fires are never mixed in one
answer; `retrieved_at` is when that region's data was retrieved. Without `bbox` it makes no
FIRMS call and returns the stored hotspots of every source, with `retrieved_at` the latest
among them (null if there are none). An invalid `bbox` (not four finite numbers, out of range,
or south not below north) returns 422 with the common error shape.

`POST /internal/passes` searches from the current sim time for `window_min` minutes (default
and maximum 1440). It uses the non-offline satellites and the 50 strongest stored hotspots
inside `region_bbox`, and returns
`{ "sim_time_min", "window_min", "simulated": true, "passes": [...] }`. Each pass is
`{ satellite_id, hotspot_id, sensor_type, start_min, end_min, min_distance_deg }`: sim minutes
for the first and last sampled step with the hotspot inside the footprint (0.5 minute steps, so
up to one step of error), and the closest sampled distance in degrees. A pass under way at the
start of the window begins at the window start; one cut off by its end ends at the last step.
An invalid `region_bbox` returns 422 with the common error shape. See
`backend/app/simulation/pass_finder.py`.

Internal routes, used only by the MCP server:

| Method and path | Purpose |
|---|---|
| `POST /internal/passes` | Body `{ region_bbox, window_min? }`; returns candidate passes, ordered by `start_min` |
| `POST /internal/observations` | Body `{ mission_id?, satellite_id, hotspot_id, at_min }`; with a `mission_id` it stores the capture and charges the satellite, without one it is a preview |

`POST /internal/observations` returns
`{ mission_id, observation_id, satellite_id, sensor_type, hotspot_id, captured_at_min,
footprint_lat, footprint_lon, reading, confidence, data_size_mb, simulated: true, persisted }`.

- **Without `mission_id`** (as in Sprint 3) it is a preview: `persisted` is false,
  `observation_id` is null, nothing is stored and no battery or storage is charged. It refuses an
  offline satellite, a battery at or below `MIN_BATTERY_PCT`, full storage, and a hotspot outside
  the footprint (409), and an unknown satellite or hotspot (404).
- **With `mission_id`** it stores the capture and charges the satellite, in one transaction and
  under a lock on the satellite row. `persisted` is true and `observation_id` is the stored row.
  The mission must exist (404) and be `executing` (409 `mission_not_executing`). The capture is
  refused (409) for the reasons above (`satellite_cannot_capture`, `hotspot_not_in_footprint`),
  and also with `capture_cooldown` if the same satellite captured the same hotspot less than
  `CAPTURE_COOLDOWN_MIN` minutes before or after `at_min`, in any mission. A refused capture
  stores and charges nothing.
- **Resources.** The stored battery and storage are the levels left by the satellite's previous
  capture. The satellite recharges between captures, not before its first: at `at_min` its battery
  is the stored value plus `RECHARGE_PCT_PER_MIN` times the minutes since its latest capture at or
  before `at_min`, capped at 100. That level must be above `MIN_BATTERY_PCT` and storage below 100
  for the capture; then the battery is charged `CAPTURE_BATTERY_COST_PCT` and the storage
  `CAPTURE_STORAGE_COST_PCT` and both are saved.
- **Idempotent.** A repeat of a stored capture (same mission, satellite, hotspot and `at_min`)
  returns the stored row, creates no second one and charges nothing, even if the satellite could
  not capture any more or the mission has ended. This is what makes a re-run after a crash safe.

The reading is deterministic: the same satellite, hotspot and `at_min` always give the same
values, derived from a hash, in the per-sensor shapes of section 4. `data_size_mb` is 120 optical,
250 radar, 40 thermal, 20 weather. See `backend/app/simulation/observation.py` and
`backend/app/services/observations.py`.

## 7. MCP server: `satellite-ops`

Streamable HTTP at `http://localhost:8100/mcp`. Thin adapter over the backend API.
Every call the agents make for a mission is recorded as an `audit_events` row of kind `tool_call`
(tied to the mission whose run is current) and is also logged. The backend client logs each call (tool, argument summary, duration in
milliseconds, outcome) through one function, `record_call` in `backend/app/mcp/client.py`. `GET /health` on
the same port returns `{ "status": "ok" }` as a liveness check.

| Tool | Input | Output |
|---|---|---|
| `list_satellites` | none | `{ sim_time_min, simulated, satellites }`: capability, status, battery, storage |
| `get_satellite_status` | `satellite_id: int` | One satellite with orbit, footprint and current position |
| `get_hotspots` | `region_bbox` | `{ retrieved_at, hotspots }`, each with `source`, `confidence`, `simulated` (calls `GET /hotspots`) |
| `find_passes` | `region_bbox`, `window_min?` | `[{ satellite_id, hotspot_id, sensor_type, start_min, end_min, min_distance_deg }]` |
| `simulate_observation` | `satellite_id`, `hotspot_id`, `at_min`, `mission_id?` | An observation: stored and charged (`persisted: true`, with `observation_id`) when `mission_id` is the ID of an executing mission, a preview (`persisted: false`) without one |

Every tool has a typed input and a typed output, published as JSON schemas. Results carry
`simulated` or `source` as the backend returned them. A backend failure is an MCP tool error
with a message that names the problem: the backend's own message for 404, 409 and 422; "not
reachable at BACKEND_URL" if it is down; "did not answer within 5 seconds" on a timeout. The
server reads `BACKEND_URL` (default `http://localhost:8000`), imports nothing from `backend/`
and opens no database connection.

## 8. Mission events (SSE)

`GET /missions/{id}/events` is a server-sent event stream (`text/event-stream`). Each message is
`data: {"type": str, "at": iso8601, "data": object}`, where `type` is one of the eight below and
`at` is UTC. The stream starts with `retry: 1000` (the browser reconnects after a second).

| `type` | `data` | When |
|---|---|---|
| `status_changed` | `{ status, previous? }` | the mission changes status |
| `agent_step` | `{ agent, step, summary, duration_ms }` | a graph node finishes; `agent` is `commander`, `planner`, `safety` or `executor`, `step` the node name, `duration_ms` the time since the previous step of the run |
| `tool_call` | `{ tool, arguments, duration_ms, outcome }` | an MCP call made while the mission runs (`outcome` as in the call record) |
| `plan_ready` | `{ plan, safety }` | the plan has its safety report |
| `awaiting_approval` | `{ assignments }` | the run pauses for the operator |
| `capture` | `{ observation }` | one capture is stored; `observation` is the item shape of `GET /missions/{id}/observations`. Exactly one per stored capture; a repeat of a stored capture sends none |
| `report_ready` | `{ report }` | the report is stored, before the terminal status |
| `error` | `{ message }` | the mission failed, before the terminal status |

**On connect** the stream sends a snapshot built from the audit trail and the stored rows, in the
order things happened, then live events. From the audit trail: every `status_changed` (the whole
history), `agent_step`, `tool_call` and, for a failed mission, `error`. From the rows: `plan_ready`
and `awaiting_approval` just before the change to `awaiting_approval`, one `capture` per stored
capture at the time it was stored, and `report_ready` just before the change to `completed`.
Decisions and skipped captures are audited but are not stream events. The current status is always
last. A mission from before the audit trail has only what its rows say. The channel flushes the
audit queue and subscribes before it reads the database, and a live event the snapshot already
held (same status, same capture ID, same plan, same step or tool call, which share the time they
were recorded with) is dropped, so a
client that connects mid-mission gets the earlier events first, then the new ones, in order and
without repeats. Every client of a mission receives every event.

**Heartbeat and end.** An idle stream sends the comment `: heartbeat` every 15 seconds. The stream
ends after the `status_changed` event of a terminal status (`completed`, `rejected`, `failed`), or
right after the snapshot if the mission has already ended; a client must close its `EventSource`
then, or the browser reconnects. A dropped connection reconnects and gets a new snapshot, so the
page shows no gap; a client applies events idempotently.

The channel is in the backend process (`services/mission_events.py`): the runner publishes status
changes, agent steps, the plan and the report, a stored capture publishes itself after it commits,
and the MCP client reports each call (tied to the mission whose run is current).

**The audit trail** (`services/audit.py`, `AuditLog.record`) is written beside the events: the
runner records each state change, agent step, decision, failure and skipped capture, and the
channel records each tool call, with the same time as the live event. `record` never waits and
never raises: it stamps the event and queues it, and one background task writes the queue in order,
so events recorded from synchronous code keep their order. A write that fails is logged and that
row is lost; the mission goes on. `flush` waits for the queue; `GET .../audit` and the stream's
snapshot call it first.
