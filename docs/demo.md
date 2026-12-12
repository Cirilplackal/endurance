# Demo

A two minute demonstration of one mission, from objective to report.

Recordings:

- [Synthetic data](demo/endurance-demo-synthetic.mp4) (108 s), northern California, offline.
- [Live NASA FIRMS data](demo/endurance-demo-firms.mp4) (95 s), central Africa, recorded on
  2026-12-12. The fires are real detections; the satellites and captures are simulated.

## Before you start
1. Start from an empty database, so storage and the capture cooldown cannot spoil the run:
   `docker compose down -v`, then `docker compose up --build`. This deletes earlier missions.
2. Have Ollama running with `qwen3:4b` pulled. Without a model, set `LLM_PROVIDER=fake`.
3. Start the frontend and open `http://localhost:3000`. Use a window at least 1440 pixels wide.
4. Choose the data:
   - **Synthetic:** leave `FIRMS_MAP_KEY` empty. Use the region "Northern California".
   - **Live:** set `FIRMS_MAP_KEY`. Pick a region that has fires that day (rotate the globe on the
     Overview and look); in December that was "Central Africa".
5. Run one mission as a rehearsal, then reset again. The first model call is slow while the model
   loads.

## Script

| Time | Do | Show | Say |
|---|---|---|---|
| 0:00 | Open **Overview**. Drag the globe to the fires | Four satellites on their orbits, fire squares, the "Simulated" tag, the count line | "ENDURANCE plans wildfire observations for a simulated satellite fleet. Everything here runs on this laptop." |
| 0:10 | Open **Missions**. Write "Check the fires in northern California: heat and smoke.", choose the region, press **Create mission** | The form, then the mission in the list as "Planning" | "I say what I want to know. I do not choose satellites or times." |
| 0:20 | Wait | The timeline filling: sensors chosen, tools called, passes found | "Three agent roles work on it. They reach the world only through tools, and every step is recorded." |
| 0:40 | Scroll to the plan | Assets, targets, pass times, reasons, "Generated", the safety result | "The model picked passes from a list the code built. Plain code, not the model, checked battery, storage, sensors and timing." |
| 0:55 | Press **Approve plan** | Captures appearing, hotspots filling | "Nothing moves until a person approves. This pause even survives a restart." |
| 1:05 | Press **Replay** | Footprints, the capture line, the clock running | "Here is each capture replayed where and when it happened." |
| 1:20 | Select the first capture | The inspector: reading, confidence, "Simulated" | "Every capture says what it saw and that it is simulated." |
| 1:30 | Scroll to **Report** | Targets with combined confidence, then the narrative tagged "Generated" | "Every figure comes from stored data. The model only words it, and a number it invents is rejected." |
| 1:45 | Scroll to **Audit trail**, press a time | The event's payload | "And anyone can trace how we got here." |
| 2:00 | End | | |

## If something goes wrong
- **"No safe plan exists":** the satellites are out of storage, or nothing passes over the region.
  Reset the database, or choose another region.
- **"No capture succeeded":** every capture was inside the cooldown of an earlier mission. Reset the
  database.
- **The plan is tagged "Rule-based":** the model's reply was unusable twice and the fallback planner
  took over. Say so; it is the designed behaviour.
- **The report narrative is tagged "Template":** the model could not write it. The figures are the
  same.

## Recording it again
With the stack and the frontend running on an empty database, in `frontend/`:

```bash
node scripts/record-demo.mjs ../docs/demo/endurance-demo-synthetic.mp4 "Northern California" "Check the fires in northern California: heat and smoke."
```

It drives an installed Chrome through the script above and writes the video; no screen recorder is
needed. For a picture without the development badge, run `pnpm build` and `pnpm start` instead of
the dev server. Keep a recording over 10 MB out of the repository. The recording does not drag the
globe, so on live data it opens on whatever side faces the camera.
