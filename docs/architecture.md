# Architecture

How ENDURANCE is put together: the parts, how data moves between them, what the agents do, and
where each hard rule is enforced. Exact shapes (tables, routes, tools, events) are in
[`contracts.md`](contracts.md).

All satellite positions, telemetry and observations are simulated. The only outside data source is
NASA FIRMS (active fire detections), and it is optional.

## Components

```mermaid
flowchart LR
    operator(["Operator"])

    subgraph browser["Browser"]
        ui["Next.js app<br/>globe, missions, report, audit"]
    end

    subgraph compose["Docker Compose"]
        api["FastAPI backend<br/>routes, services, mission runner,<br/>LangGraph agents"]
        mcp["satellite-ops<br/>MCP server"]
        db[("PostgreSQL")]
    end

    subgraph host["Host machine"]
        ollama["Ollama<br/>qwen3:4b"]
    end

    firms["NASA FIRMS<br/>optional"]

    operator --> ui
    ui -- "REST" --> api
    api -- "server-sent events" --> ui
    api -- "MCP, Streamable HTTP" --> mcp
    mcp -- "HTTP, backend API" --> api
    api -- "SQL" --> db
    api -- "structured calls" --> ollama
    api -. "only with FIRMS_MAP_KEY" .-> firms
```

| Part | Folder | Job |
|---|---|---|
| Frontend | `frontend/src/` | Draws the globe, sends the operator's objective and decision, follows a mission live |
| API | `backend/app/api/` | Routers only |
| Services | `backend/app/services/` | Business logic: missions, the runner, captures, events, audit trail |
| Simulation | `backend/app/simulation/` | Orbits, footprint, passes, battery and storage. Pure: no I/O |
| Agents | `backend/app/agents/` | Commander, Planner, Safety. They import no database, service or HTTP client |
| Orchestration | `backend/app/orchestration/` | The LangGraph graph, its state and its Postgres checkpointer |
| Model access | `backend/app/llm/` | One provider interface: Ollama, or a fixed-answer fake for tests |
| MCP server | `mcp-servers/satellite-ops/` | A thin adapter over the backend API with five tools. No database, no simulation |

The agents run inside the backend process but reach the world only through the MCP server, which
calls back into the backend's API.

## How data moves in one mission

```mermaid
sequenceDiagram
    actor Operator
    participant UI as Frontend
    participant API as Backend
    participant Graph as Mission graph
    participant MCP as MCP server
    participant LLM as Model
    participant DB as PostgreSQL

    Operator->>UI: objective, region, priority
    UI->>API: POST /missions
    API->>DB: mission row, planning
    API-->>UI: 202 with the mission
    UI->>API: GET /missions/{id}/events
    Graph->>LLM: which sensors does the objective need?
    Graph->>MCP: get_hotspots, list_satellites, find_passes
    MCP->>API: the same facts over HTTP
    Graph->>LLM: choose from the numbered passes
    Graph->>Graph: deterministic safety check
    Graph->>DB: checkpoint, status awaiting_approval
    API-->>UI: plan_ready, awaiting_approval
    Operator->>UI: approve
    UI->>API: POST /missions/{id}/decision
    loop each planned capture
        Graph->>MCP: simulate_observation
        MCP->>API: POST /internal/observations
        API->>DB: store capture, charge satellite
        API-->>UI: capture
    end
    Graph->>LLM: summarise these facts
    Graph->>DB: report, status completed
    API-->>UI: report_ready, completed
```

Every step, tool call, decision, status change and failure is also written to `audit_events`. A
client that connects late gets the steps, tool calls, status history and failures back from it.

## Agent workflow

```mermaid
flowchart TD
    start(["Mission created"]) --> parse["commander_parse<br/>one model call: sensors needed"]
    parse --> plan["planner_allocate<br/>facts through MCP, model picks passes"]
    plan -- "two bad replies or no model" --> greedy["greedy fallback planner"]
    plan --> safety{"safety_validate<br/>deterministic"}
    greedy --> safety
    safety -- "no safe plan" --> failed(["failed"])
    safety -- "passed" --> wait["await_approval<br/>interrupt, saved in Postgres"]
    wait -- "reject" --> rejected(["rejected"])
    wait -- "approve" --> execute["execute<br/>one MCP call per capture"]
    execute -- "nothing captured" --> failed
    execute --> report["commander_report<br/>facts in Python, words from the model"]
    report --> done(["completed"])
```

- **The model decides little.** It names the sensors, picks pass numbers from a list the code
  built, and words the report. It never writes an ID, a time or a figure.
- **Every model step has a way out.** The planner falls back to a rule-based planner; the report
  falls back to a template; the commander step fails the mission with a message.
- **The pause survives a restart.** The graph state is checkpointed after every step, and the
  backend continues unfinished missions when it starts.

## Mission statuses

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> planning
    planning --> awaiting_approval
    awaiting_approval --> executing: approve
    awaiting_approval --> rejected: reject
    executing --> completed
    draft --> failed
    planning --> failed
    awaiting_approval --> failed
    executing --> failed
    completed --> [*]
    rejected --> [*]
    failed --> [*]
```

`services/mission_states.py` is the one place these moves are written down; anything else answers
409.

## Where each hard rule is enforced

| Rule | Enforced in | Checked by |
|---|---|---|
| A model is never the only authority for safety or resources | `agents/safety.py` checks every plan; `services/observations.py` checks again at capture time under a row lock | `tests/unit/agents/test_safety.py`, `tests/integration/services/test_observations.py` |
| Simulated data is always labelled | `"simulated": true` in the API schemas; a CHECK on `observations`; "Simulated" tags in the UI | schema and component tests |
| External data keeps `source` and `retrieved_at` | the `hotspots` table and `geospatial/firms.py`; carried into the report | `tests/unit/geospatial/test_firms.py`, `tests/unit/agents/test_report.py` |
| PostgreSQL is the source of truth | the runner writes each node's output and status to the `missions` row; captures and audit events are rows | `tests/integration/services/test_mission_runner.py` |
| Agents reach the outside world only through MCP tools | the agent modules import no database, service or HTTP client | `tests/unit/agents/test_nodes.py` walks their imports |
| Runs offline on synthetic data; tests never use the network | `geospatial/synthetic.py` fallback; local globe imagery; `LLM_PROVIDER=fake` | `tests/e2e/` blocks outbound connections |
| No paid service is mandatory | FIRMS is optional and free; the model runs locally | the end-to-end tests run with no key |
