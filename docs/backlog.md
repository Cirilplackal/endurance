# Backlog

The next work, in priority order. Sizes: **S** under half a day, **M** about a day, **L** several
days. The first five have issues labelled `backlog`. Order: what can break a demo or expose the
machine first, then what helps the operator, then the larger Phase 2 capabilities.

| # | Item | Why | Size | Issue |
|---|---|---|---|---|
| 1 | Free satellite storage with a simulated downlink | Storage is never freed, so after enough missions no new mission can plan | S | [#68](https://github.com/Cirilplackal/endurance/issues/68) |
| 2 | Safety check sees recent captures (cooldown) | A plan can hold captures that execution refuses, and a repeated mission can fail | M | [#69](https://github.com/Cirilplackal/endurance/issues/69) |
| 3 | Keep the local stack off the network | Ports are open on every interface with the example password and no authentication | S | [#70](https://github.com/Cirilplackal/endurance/issues/70) |
| 4 | Edit a plan before approving it | One unwanted capture means rejecting the whole plan | M | [#71](https://github.com/Cirilplackal/endurance/issues/71) |
| 5 | RAG with Qdrant | The agents know only what the tools return | L | [#72](https://github.com/Cirilplackal/endurance/issues/72) |
| 6 | Finish the planner spike (tool calling, thinking mode) | Held from sprint 5; decides whether the model should call tools itself | S | [#56](https://github.com/Cirilplackal/endurance/issues/56) |
| 7 | Draw a region on the globe | A mission is limited to the eight preset regions | M | |
| 8 | The other three MCP servers | One server holds all five tools; more sources need their own | L | |
| 9 | The other four agent roles | Phase 1 has three of the seven planned roles | L | |
| 10 | WebSocket telemetry | Server-sent events carry mission progress only; live satellite telemetry is polled | M | |
| 11 | The remaining dashboard modules | Phase 1 has the Overview and Missions modules only | L | |

Smaller things noted along the way, to be picked up with related work: audit rows are lost rather
than retried if the database is down; `"ollama": "ok"` does not check that the model is pulled;
observed hotspots are hard to see where fires cluster; branch protection on `master`.
