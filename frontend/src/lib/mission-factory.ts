// Test factory for missions: a mission waiting for approval by default, with any field overridable.
import type {
  Assignment,
  AuditEvent,
  Mission,
  MissionPlan,
  MissionReport,
  Observation,
  SafetyReport,
} from "@/types/mission";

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

/** Builds a stored report: two targets (one real, one simulated), two satellites, one skip. */
export function makeReport(overrides: Partial<MissionReport> = {}): MissionReport {
  return {
    summary: "The strongest fire was observed twice. The data is simulated.",
    observations: 2,
    skipped: 1,
    facts: {
      planned: 3,
      captured: 2,
      skipped_count: 1,
      targets: [
        {
          hotspot_id: 11137,
          lat: 42.4,
          lon: -121.75,
          source: "synthetic",
          retrieved_at: "2026-11-17T17:00:00Z",
          detection_confidence: 0.55,
          captures: 2,
          sensors: ["thermal", "optical"],
          confidence: 0.724,
          provenance: "simulated",
          confidence_provenance: "simulated",
        },
        {
          hotspot_id: 130509,
          lat: -36.5,
          lon: 147.25,
          source: "firms",
          retrieved_at: "2026-11-17T17:00:00Z",
          detection_confidence: 0.15,
          captures: 0,
          sensors: [],
          confidence: 0.15,
          provenance: "real",
          confidence_provenance: "real",
        },
      ],
      satellites: [
        { satellite_id: 3, callsign: "PGS-03", sensor_type: "thermal", captures: 2, skipped: 0, provenance: "simulated" },
        { satellite_id: 1, callsign: "ORN-01", sensor_type: "optical", captures: 0, skipped: 1, provenance: "simulated" },
      ],
      skipped: [
        {
          satellite_id: 1,
          callsign: "ORN-01",
          hotspot_id: 130509,
          start_min: 27712153,
          reason: "ORN-01 battery is below the limit.",
          provenance: "simulated",
        },
      ],
    },
    narrative: {
      summary: "The strongest fire was observed twice. The data is simulated.",
      follow_ups: ["Observe hotspot 130509 again."],
      source: "llm",
      model: "ollama:qwen3:4b",
      fallback_reason: null,
    },
    ...overrides,
  };
}


/** Builds one audit event; `overrides` replace any field. */
export function makeAuditEvent(overrides: Partial<AuditEvent> = {}): AuditEvent {
  return {
    id: 1,
    mission_id: 8,
    kind: "tool_call",
    actor: "find_passes",
    summary: "find_passes: ok (190.0 ms)",
    payload: { arguments: "{}", duration_ms: 190, outcome: "ok", attempts: 1, detail: "" },
    created_at: "2026-11-19T12:00:05.123456Z",
    ...overrides,
  };
}
