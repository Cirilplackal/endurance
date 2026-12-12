# Troubleshootings

Problems we hit while building ENDURANCE, what caused them and how we fixed them. Written so the
next person (or the next agent) does not repeat the search.

**When to add an entry.** Any bottleneck, surprise or dead end that cost real time. If it belongs
to one ticket, also put one line about it in that day's `docs/log.md` entry and link here. If it
is not tied to the current work (tooling, environment, a library limit), it lives only here.

**Entry template**, newest first within each area:

```
### Short title (ticket, date)
- **Symptom:** what we saw.
- **Cause:** why it happened.
- **Fix:** what we did.
- **Lesson:** what to do or check next time.
```

---

## Data and external services

### FIRMS returned no hotspots, even for the whole world (E3.1, 2026-11-16)
- **Symptom:** a valid key gave HTTP 200 and a CSV with only the header row for every region.
- **Cause:** the adapter requested `VIIRS_SNPP_NRT`, whose data ended on 2026-11-02. A header-only answer looks exactly like "no fires today".
- **Fix:** switched to `VIIRS_NOAA21_NRT` (same columns). Found by asking FIRMS which sources are current: `/api/data_availability/csv/<key>/ALL`. See PR #31.
- **Lesson:** an empty answer from an external service is not proof that the call is right. Check the service's own availability endpoint before trusting a source, and test once with a real key early.

### Real and invented fires appeared in the same answer (E3.5, 2026-11-16)
- **Symptom:** a region request with FIRMS working returned the 5 seeded synthetic fires next to the real ones.
- **Cause:** the list query filtered by region only, and the synthetic seed is stored in the same table.
- **Fix:** a region answer holds only the source it just used. A quiet real region now returns an empty list.
- **Lesson:** when two sources share a table, decide per request which source answers. An integration test with a fake FIRMS caught it.

### Exact float comparison failed on CI only (E2.2, 2026-11-16)
- **Symptom:** the "fixture is up to date" test passed locally and failed in CI (`-55.82627801465957` against `-55.826278014659565`).
- **Cause:** the last digit of a float from `asin` and `atan2` differs between platforms.
- **Fix:** compare positions with a tolerance (1e-9 degrees) and the rest exactly.
- **Lesson:** never compare computed floats with `==` across machines.

### 4 satellites, 50 hotspots, 24 hours was too slow to do naively (E3.2, 2026-11-16)
- **Symptom:** the plain search needs about 576,000 distance calculations; the issue wants it under 1 second.
- **Cause:** every satellite step was checked against every hotspot with a full great-circle formula.
- **Fix:** skip a hotspot when its latitude differs from the satellite's by more than the footprint radius, since the distance can never be smaller than that gap. Results are identical; the search takes about 0.12 s.
- **Lesson:** look for an exact, cheap lower bound before optimising the expensive part.

## Frontend and globe

### A world-sized hotspot request is useless on the map (E3.5, 2026-11-16)
- **Symptom:** asking `GET /hotspots?bbox=-180,-90,180,90` took 6.7 s, stored 25,445 rows, and returned 200 hotspots that were all `brightness_k` 367.0.
- **Cause:** FIRMS returns every detection worldwide for the day; VIIRS brightness saturates at 367 K, so "strongest first" cannot rank them, and the limit of 200 keeps an arbitrary slice.
- **Fix:** the globe asks for the eight fire-prone regions separately (`frontend/src/lib/regions.ts`), in parallel. Each is cached by the backend for 15 minutes, and one failing region does not hide the others.
- **Lesson:** a map overview needs balanced coverage, not a global top-N. Also note that one wide request fills the database quickly; the backend has no cap on the size of a `bbox` yet.


### The orbit line looked attached to the satellite (E2.3, 2026-11-16)
- **Symptom:** each orbit line began at its satellite and moved with it.
- **Cause:** it was the ground track of the next orbit from the current time (`orbitTrack`), which always starts at the satellite.
- **Fix:** draw a closed ring through the satellite with Earth rotation held at the current time (`orbitRing`). The satellite now travels along a ring that does not chase it.
- **Lesson:** an "orbit" in the UI is a shape, not a trail. Look at the picture, not only the numbers.

### Clicking a satellite did nothing (E2.3, 2026-11-16)
- **Symptom:** the satellites were visible but a click on one selected nothing.
- **Cause:** the orbit line passes through the marker, and `scene.pick` returns the top-most object, which was the line.
- **Fix:** use `scene.drillPick` and take the first hit that is a satellite.
- **Lesson:** with overlapping objects, ask for every hit under the cursor, not the first.

### No satellites and the clock read `SIM --` (E2.4, 2026-11-16)
- **Symptom:** the globe was empty with the backend running.
- **Cause:** the running Docker image was built before `/sim/clock` existed, so live mode never got a time.
- **Fix:** if `/sim/clock` fails, take the sim time from `GET /fleet` at the default speed. Rebuilding with `docker compose up --build` also fixes it.
- **Lesson:** a frontend that depends on a new route should degrade, because the backend image can be older than the branch.

### `--globe-ink is not defined` after switching branches (E2.3, 2026-11-16)
- **Symptom:** the dev server threw `CSS variable --globe-ink is not defined` although `globals.css` had it.
- **Cause:** Turbopack kept serving CSS compiled before a branch switch.
- **Fix:** a real edit to `globals.css` (saving a trivial change) made it recompile; restarting the dev server also works.
- **Lesson:** after switching branches, if styles look stale, restart the dev server. Do not run `pnpm build` while `pnpm dev` is running; they share `.next`.
- **Happened again (E3.5):** `--globe-hotspot is not defined` after adding a variable. Saving any real edit to `globals.css` (add a blank line, save, remove it) made Turbopack rebuild it.

### A screenshot or click missed because the satellites move (E2.3, 2026-11-16)
- **Symptom:** clicks on a satellite in the browser pane never hit.
- **Cause:** at 5 simulated minutes per second a marker moves about 100 px per second, faster than a click round trip.
- **Fix:** for testing, freeze sim time (a temporary hook, removed before the commit) and click the still marker.
- **Lesson:** to test interaction with moving things, freeze the clock; do not try to be quick.

## MCP and agents

### Two versions of the MCP library (E3.4, 2026-11-16)
- **Symptom:** the backend resolved `mcp` 1.30 while the server resolved `mcp` 2.3.
- **Cause:** `langchain-mcp-adapters` requires `mcp<2`, and only the backend uses it. The two versions speak the same protocol and interoperate.
- **Fix:** kept both. A small `mcp_compat.py` in the server picks `MCPServer` (2.x) or `FastMCP` (1.x), so the backend tests can run the real server code in-process.
- **Lesson:** a version cap in one package can hold the whole project back. To remove it later, replace the adapters package with our own LangChain wrapper (about 50 lines). See the PR #35 description.

### A tool error was reported as a generic failure (E3.4, 2026-11-16)
- **Symptom:** a tool that raised an error came back as `MCP call failed: McpToolError: ...` instead of a tool error.
- **Cause:** anyio wraps exceptions raised inside a session in an `ExceptionGroup`, so `except McpError` never matched.
- **Fix:** flatten the group, find the real error and re-raise it; classify timeouts and connection errors from the leaves.
- **Lesson:** with anyio or task groups, always unwrap exception groups before deciding what failed.

### `Attempted to exit cancel scope in a different task` in tests (E3.3, 2026-11-16)
- **Symptom:** every test using an async fixture that held an open MCP client errored at teardown.
- **Cause:** an MCP client must open and close in the same task; pytest-asyncio runs fixtures and tests in different tasks.
- **Fix:** no fixture holds the client. Helpers open a client around each call (`tests/helpers.py`).
- **Lesson:** do not span an anyio context across a pytest fixture boundary.

### `get_hotspots` returned "Not Found" (E3.3, 2026-11-16)
- **Symptom:** the tool failed on the live stack while the other four worked.
- **Cause:** it calls `GET /hotspots`, which belonged to a later ticket (E3.5) and did not exist yet.
- **Fix:** built the backend route first, as its own PR (#34).
- **Lesson:** when a tool depends on a route in another ticket, say so in the PR and plan the order; a smoke test over all tools needs every route.

## Local environment and tooling

### Cesium cropped the region it was asked to frame (E4.6, 2026-11-17)
- **Symptom:** after opening a mission the globe showed only a strip of its region, or none of the outline.
- **Cause:** two things. `camera.setView({ destination: rectangle })` fits the rectangle by its width, so on a wide, short canvas the height does not fit. And the canvas shrank after the call, when the detail panel below it mounted.
- **Fix:** `framingBox` widens the box until its height fits the canvas aspect, and the detail panel has a fixed height so the canvas never resizes after framing.
- **Lesson:** frame the camera from the canvas size, and keep the canvas size stable once it is framed.

### A browser screenshot showed the page before the click took effect (E4.6, 2026-11-17)
- **Symptom:** screenshots right after a click or a typed value showed the old state, and a "missing" error that was really there a moment later.
- **Cause:** the capture can run before React has re-rendered; typing through key events also missed a controlled textarea until a field value was set directly.
- **Fix:** wait a second or two before capturing, and read the DOM with a script when a screenshot looks wrong.
- **Lesson:** check the DOM before concluding a feature is broken.

### A helper that waited on finished tasks froze the event loop (E5.2, 2026-11-17)
- **Symptom:** a test hung and its own timeout never fired, even `asyncio.wait_for` around the call; the process had to be killed.
- **Cause:** `while self._tasks: await asyncio.gather(*self._tasks.values())`. A finished task stays in the dict until its done callback runs, and the callback needs the event loop to take a turn. `gather` on tasks that are already done returns without yielding, so the loop condition never changed and the loop never got its turn.
- **Fix:** wait only on tasks that are not done: `while pending := [t for t in tasks if not t.done()]: await gather(*pending)`.
- **Lesson:** a `while` that depends on a callback must yield to the event loop each time round; a timeout cannot rescue code that never awaits anything.

### An HTTP test client hides the timing of a stream (E5.2, 2026-11-17)
- **Symptom:** a test of the server-sent event route could not show which events came before a connection and which after.
- **Cause:** `httpx.ASGITransport` collects the whole response body before it returns, so a stream is only seen once it has ended.
- **Fix:** test the generator behind the route (`follow`) for order, duplicates and heartbeats, and the route for its headers, its 404 and a finished mission; check live behaviour with `curl -N` against the real stack.
- **Lesson:** test streaming logic below the HTTP layer.

### A test hung on the first mission because of an open transaction (E4.5, 2026-11-17)
- **Symptom:** the first mission API test never finished; the background task stayed in the checkpointer's first call until the timeout.
- **Cause:** LangGraph creates its tables with `CREATE INDEX CONCURRENTLY`, and PostgreSQL makes that statement wait for every transaction in the database that started before it. The test's shared session had a transaction open, so the statement waited for the test, and the test waited for the mission.
- **Fix:** `MissionRunner.prepare()` creates the tables once, at app startup (and in the test fixture, before any session opens a transaction). A runner test checks that it waits for an open transaction and then finishes.
- **Lesson:** a step that waits on other transactions must run when none are open, not on the first request; keep sessions in tests short.

### The spike printed nothing for an hour and looked hung (E4.4, 2026-11-17)
- **Symptom:** `uv run python -m scripts.planner_spike` showed no output and finished no experiment; Ollama showed the model idle.
- **Cause:** it was not hung. Python buffers stdout when it is piped, so lines only appeared at exit, and a model-driven run really takes about 140 s because each tool result (hundreds of passes) is sent back into the model's 4096-token context.
- **Fix:** run with `python -u` (or `PYTHONUNBUFFERED=1`) and print one line per scenario; a short traced script showed where the time went.
- **Lesson:** for any long experiment, print progress per step and run unbuffered; keep tool results small when a small model reads them.

### Sustained GPU load overheated the laptop (E4.4, 2026-11-17)
- **Symptom:** the user reported the laptop overheating during the planner spike; the GPU read 79 C at 97 percent load.
- **Cause:** the spike runs the model back to back for tens of minutes, thinking mode makes each reply longer.
- **Fix:** stopped the run, unloaded the model (`ollama stop qwen3:4b`), added `--runs`, `--pause-s` and `--thinking-only` to the script, and moved the full run to E5.5 (#56).
- **Lesson:** long model runs need cool-down pauses and a way to run a small sample first.

### psycopg refused the Windows event loop in async tests (E4.3, 2026-11-16)
- **Symptom:** the LangGraph checkpointer waited 10 s and raised `PoolTimeout`; the log said `Psycopg cannot use the 'ProactorEventLoop' to run in async mode`.
- **Cause:** the Postgres checkpointer uses `psycopg`, not `asyncpg`, and psycopg's async mode needs a selector event loop. Windows defaults to the proactor loop. Linux (CI, Docker) is not affected.
- **Fix:** `tests/conftest.py` implements `pytest_asyncio_loop_factories` and returns `asyncio.SelectorEventLoop` on Windows. The hook must return a non-empty mapping on every platform (returning `None` elsewhere made all 32 async test modules fail on Linux CI), so other platforms get `asyncio.new_event_loop`. The app itself is unchanged because it runs in Docker.
- **Lesson:** a second Postgres driver brings its own platform limits; run the integration tests on the same OS family the app runs on, or pin the loop in the test setup. The loop setting is not needed to run the stack with `docker compose`.

### mypy rejected `sorted(..., key=...)` inside `pytest.mark.parametrize` (E4.1, 2026-11-16)
- **Symptom:** `Argument "key" to "sorted" has incompatible type ...; expected Callable[[object], ...]` on a parametrize argument, although the key function was correctly typed.
- **Cause:** `parametrize` accepts a loose iterable of objects, so mypy infers the element type of an inline `sorted(...)` call as `object`, and the typed key no longer fits.
- **Fix:** compute the sorted lists once at module level (`ALLOWED_SORTED = sorted(ALLOWED, key=_name)`) and pass the names to `parametrize`.
- **Lesson:** build test data in typed variables first, then hand it to `parametrize`.

### Integration tests could not connect to the Docker Postgres (E2.4, 2026-11-16)
- **Symptom:** `password authentication failed for user "endurance"`, even with the password from `.env`.
- **Cause:** the Postgres volume was created with an older password; changing `.env` later does not change it.
- **Fix:** run a throwaway Postgres for the tests: `docker run -d --name endurance-test-pg -e POSTGRES_USER=endurance -e POSTGRES_PASSWORD=pw -p 5433:5432 postgres:18`, then `TEST_DATABASE_URL=postgresql+asyncpg://endurance:pw@localhost:5433/endurance_test`. Remove it afterwards. (Resetting the main database is `docker compose down -v`, which deletes its data.)
- **Lesson:** keep test databases separate from the app database.

### The shell tool rejected some multi-line commands (2026-11-16)
- **Symptom:** `unexpected EOF while looking for matching '` on commands with a heredoc.
- **Cause:** the Bash tool in this environment mis-parsed heredocs whose text contained an apostrophe.
- **Fix:** write such files with the file-writing tool, or phrase the text without apostrophes.
- **Lesson:** for long file contents use the Write tool, not a heredoc.

### `python` was not the project interpreter (2026-11-16)
- **Symptom:** `ModuleNotFoundError: No module named 'httpx'` inside the backend container.
- **Cause:** the container runs the app through `uv run`; the system `python` has no packages.
- **Fix:** run scripts with `docker compose exec -T backend uv run --no-dev --no-sync python -`.
- **Lesson:** in a `uv` project always run through `uv run`.

### The in-app browser gave stale screenshots and slow animation (E5.3, 2026-11-18)
- **Symptom:** screenshots showed the page as it was a few seconds earlier, clicks seemed to do nothing, the sim clock advanced only about once a second and a half-second animation could not be seen or timed.
- **Cause:** the Browser pane was hidden, so Cesium ran as a background page (about one frame per second).
- **Fix:** show the pane before judging anything visual, wait a moment after an action before the screenshot, and measure render cost by calling `scene.render()` in a loop in the page instead of counting frames. Behaviour that depends on frames, such as the half-second capture line, is covered by unit tests of the timing (`capturesPassed`).
- **Lesson:** frame timing from a hidden pane means nothing; use per-render cost.

### A Cesium polygon that changes every frame is expensive (E5.3, 2026-11-18)
- **Symptom:** two footprints raised the render time of the scene from 14 ms to 46 ms.
- **Cause:** an entity polygon with a `CallbackProperty` hierarchy rebuilds its mesh on the main thread every frame.
- **Fix:** build the circle once with `EllipseGeometry` at latitude 0, longitude 0 and set the primitive `modelMatrix` each frame (`lib/footprint.ts: footprintRotation`). Cost fell to 1.3 ms.
- **Lesson:** move a mesh with a matrix; rebuild it only when its shape changes. A polyline with a callback is cheap, a polygon is not.

### The dev stack ran out of storage and no mission could plan (E6.2, 2026-11-19)
- **Symptom:** every new mission on the Docker stack failed in about 20 seconds with `No safe plan exists: every candidate pass would break a safety rule (sensor, availability, battery or storage).` Missions 36 to 41 did.
- **Cause:** a capture adds 40 MB to a satellite and storage is never freed (contracts section 1), so after enough missions every satellite is at 100% storage and the safety check refuses all of them. `GET /fleet` showed storage 100 for all four.
- **Fix:** none in this change. To start again, `docker compose down -v` (drops the database) or set `storage_pct = 0` and `battery_pct = 100` on the satellites in Postgres. I did not do either on the shared dev database.
- **Lesson:** the demo (E6.5) needs a reset of the fleet, or a way to downlink storage, or it will run out after a few missions; worth a decision with the cooldown point from E5.1.


## Playwright without a browser download
- **Symptom:** `pnpm exec playwright install chromium` needs to download a browser, which a restricted network may block.
- **Cause:** Playwright uses its own browser builds by default.
- **Fix:** with Chrome installed, set `PLAYWRIGHT_CHANNEL=chrome`; `frontend/playwright.config.ts` passes it to Playwright as the browser channel.
- **Lesson:** keep the browser choice in an environment variable, so the same test runs on a laptop, in a sandbox and in CI.

### Docker Desktop crashed on start over a stale socket (E6.4, 2026-12-12)
- **Symptom:** `docker info` could not reach the engine; Docker Desktop showed an error and closed. Its backend log said `initializing Secrets Engine: ... rename ...docker-secrets-engine/engine.sock ...engine.sock.stale: The file cannot be accessed by the system`.
- **Cause:** a socket file left behind when Docker last stopped uncleanly (exit status `0x40010004` in the log).
- **Fix:** starting Docker Desktop a second time worked. If it keeps failing, quit Docker Desktop and remove that `engine.sock` file (or restart Windows).
- **Lesson:** read `%LOCALAPPDATA%\Docker\log\host\com.docker.backend.exe.log` before assuming the engine is just slow.

### Another PostgreSQL on port 5432 takes the stack's host connections (E6.4, 2026-12-12)
- **Symptom:** the stack was healthy, but connecting to `localhost:5432` with the stack's password gave `password authentication failed for user "endurance"`.
- **Cause:** a PostgreSQL 16 Windows service was also listening on 5432. Docker published its port without an error, and host connections went to the other server.
- **Fix:** set `POSTGRES_PORT` in `.env` to a free port and `TEST_DATABASE_URL` to match.
- **Lesson:** a container that starts is not proof that its port is the one answering.

