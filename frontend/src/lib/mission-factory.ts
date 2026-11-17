// Test factory for missions: a mission waiting for approval by default, with any field overridable.
import type { Assignment, Mission, MissionPlan, Observation, SafetyReport } from "@/types/mission";

/** Builds one assignment; `overrides` replace any field. */
export function makeAssignment(overrides: Partial<Assignment> = {}): Assignment {
  return {
    satellite_id: 3,
    hotspot_id: 130102,
    start_min: 27705121.1,
    reason: "Highest temperature indicates the strongest fire front.",
    ...overrides,
  };
}

/** Builds a plan of two assignments by default. */
export function makePlan(overrides: Partial<MissionPlan> = {}): MissionPlan {
  return {
    assignments: [makeAssignment(), makeAssignment({ satellite_id: 1, hotspot_id: 130103 })],
    summary: "Two looks at the strongest fires.",
    planner: "llm",
    ...overrides,
  };
}

/** A safety report that passed. */
export const PASSED: SafetyReport = { passed: true, issues: [] };

/** A safety report with a low-battery issue on the second assignment. */
export const FAILED_SAFETY: SafetyReport = {
  passed: false,
  issues: [
    {
      code: "low_battery",
      assignment_index: 1,
      detail: "Battery would fall to 8.0%, at or below the 10% minimum.",
    },
  ],
};

/** Builds one mission awaiting approval; `overrides` replace any field. */
export function makeMission(overrides: Partial<Mission> = {}): Mission {
  return {
    id: 8,
    objective: "Track the active fire fronts in northern California.",
    status: "awaiting_approval",
    region_bbox: [-130, 34, -114, 46],
    priority: "high",
    spec: {
      objective: "Track the active fire fronts in northern California.",
      region_bbox: [-130, 34, -114, 46],
      required_capabilities: ["thermal", "optical"],
      priority: "high",
    },
    plan: makePlan(),
    safety: PASSED,
    report: null,
    decision_note: null,
    error: null,
    created_at: "2026-11-17T15:37:05.438343Z",
    updated_at: "2026-11-17T15:37:23.000000Z",
    simulated: true,
    ...overrides,
  };
}

/** Builds one stored capture; `overrides` replace any field. */
export function makeObservation(overrides: Partial<Observation> = {}): Observation {
  return {
    id: 1,
    mission_id: 8,
    satellite_id: 3,
    callsign: "PGS-03",
    sensor_type: "thermal",
    hotspot_id: 130102,
    hotspot_lat: 42.4,
    hotspot_lon: -121.75,
    captured_at_min: 27705121.1,
    footprint_lat: 42.1,
    footprint_lon: -121.9,
    reading: { brightness_k: 351.2 },
    confidence: 0.6,
    data_size_mb: 40,
    simulated: true,
    created_at: "2026-11-17T16:12:00Z",
    ...overrides,
  };
}
