// Unit tests for the timeline text of mission events and the keys that drop repeats.
import { describe, expect, it } from "vitest";

import { describeEvent, eventKey, formatAuditTime, formatEventTime } from "./mission-events";
import { makeObservation, makePlan, PASSED } from "./mission-factory";
import type { MissionEvent } from "@/types/mission";

const AT = "2026-11-17T17:36:15.686Z";

describe("describeEvent", () => {
  it("writes a status change with the one before it", () => {
    const event: MissionEvent = {
      type: "status_changed",
      at: AT,
      data: { status: "awaiting_approval", previous: "planning" },
    };

    expect(describeEvent(event)).toBe("Status Planning → Awaiting approval");
  });

  it("writes a status with no previous one", () => {
    expect(
      describeEvent({ type: "status_changed", at: AT, data: { status: "completed" } }),
    ).toBe("Status Completed");
  });

  it("writes an agent step with its duration in seconds or milliseconds", () => {
    const step = (duration_ms: number): MissionEvent => ({
      type: "agent_step",
      at: AT,
      data: { agent: "planner", step: "planner_allocate", summary: "llm plan.", duration_ms },
    });

    expect(describeEvent(step(5049))).toBe("planner: llm plan. (5.0 s)");
    expect(describeEvent(step(240))).toBe("planner: llm plan. (240 ms)");
  });

  it("writes a tool call", () => {
    expect(
      describeEvent({
        type: "tool_call",
        at: AT,
        data: { tool: "find_passes", arguments: "{}", duration_ms: 190, outcome: "ok" },
      }),
    ).toBe("Tool find_passes: ok (190 ms)");
  });

  it("writes the plan, the wait for approval, a capture, the report and an error", () => {
    expect(
      describeEvent({
        type: "plan_ready",
        at: AT,
        data: { plan: makePlan(), safety: PASSED },
      }),
    ).toBe("Plan ready: 2 assignments, safety passed");
    expect(
      describeEvent({ type: "awaiting_approval", at: AT, data: { assignments: 4 } }),
    ).toBe("Waiting for approval of 4 assignments");
    expect(
      describeEvent({
        type: "capture",
        at: AT,
        data: { observation: makeObservation({ hotspot_id: 11137 }) },
      }),
    ).toBe("Captured hotspot 11137: PGS-03, thermal");
    expect(describeEvent({ type: "report_ready", at: AT, data: { report: {} } })).toBe(
      "Report ready",
    );
    expect(describeEvent({ type: "error", at: AT, data: { message: "No pass." } })).toBe(
      "Error: No pass.",
    );
  });
});

describe("formatEventTime", () => {
  it("is the UTC time of day with a Z", () => {
    expect(formatEventTime(AT)).toBe("17:36:15Z");
  });

  it("returns text that is not a time unchanged", () => {
    expect(formatEventTime("soon")).toBe("soon");
  });
});

describe("eventKey", () => {
  it("is the same for a status or a capture however often it arrives", () => {
    const status = (at: string): MissionEvent => ({
      type: "status_changed",
      at,
      data: { status: "executing" },
    });
    const capture = (at: string): MissionEvent => ({
      type: "capture",
      at,
      data: { observation: makeObservation({ id: 7 }) },
    });

    expect(eventKey(status("a"))).toBe(eventKey(status("b")));
    expect(eventKey(capture("a"))).toBe(eventKey(capture("b")));
  });

  it("differs between two captures, two statuses and two steps at different times", () => {
    expect(
      eventKey({ type: "capture", at: AT, data: { observation: makeObservation({ id: 1 }) } }),
    ).not.toBe(
      eventKey({ type: "capture", at: AT, data: { observation: makeObservation({ id: 2 }) } }),
    );
    expect(
      eventKey({ type: "status_changed", at: AT, data: { status: "planning" } }),
    ).not.toBe(eventKey({ type: "status_changed", at: AT, data: { status: "executing" } }));
    const step = (at: string): MissionEvent => ({
      type: "agent_step",
      at,
      data: { agent: "x", step: "s", summary: "", duration_ms: 1 },
    });
    expect(eventKey(step("2026-11-17T17:36:15Z"))).not.toBe(eventKey(step("2026-11-17T17:36:16Z")));
  });
});

describe("formatAuditTime", () => {
  it("is the UTC time of day to the millisecond with a Z", () => {
    expect(formatAuditTime("2026-11-19T12:00:05.123456Z")).toBe("12:00:05.123Z");
  });

  it("returns text that is not a time unchanged", () => {
    expect(formatAuditTime("soon")).toBe("soon");
  });
});
