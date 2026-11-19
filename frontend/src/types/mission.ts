// Types for /missions, matching docs/contracts.md, sections 5 and 6.
import type { SensorType } from "@/types/fleet";
import type { Bbox } from "@/types/hotspot";

/** Where a mission is in its lifecycle. */
export type MissionStatus =
  | "draft"
  | "planning"
  | "awaiting_approval"
  | "executing"
  | "completed"
  | "rejected"
  | "failed";

/** How urgent a mission is; the operator sets it. */
export type Priority = "low" | "normal" | "high";

/** The structured form of the operator's objective. */
export interface MissionSpec {
  objective: string;
  region_bbox: Bbox;
  required_capabilities: SensorType[];
  priority: Priority;
}

/** One satellite observing one hotspot during a pass. */
export interface Assignment {
  satellite_id: number;
  hotspot_id: number;
  // Sim minutes since the sim epoch when the pass begins.
  start_min: number;
  reason: string;
}

/** The planner's answer. `planner` says who made it: the model, or the rule-based fallback. */
export interface MissionPlan {
  assignments: Assignment[];
  summary: string;
  planner: "llm" | "greedy_fallback";
}

/** Why an assignment fails the deterministic safety check. */
export type SafetyIssueCode =
  | "capability_mismatch"
  | "low_battery"
  | "storage_full"
  | "satellite_unavailable"
  | "no_pass";

/** One reason an assignment fails the safety check. `assignment_index` counts from 0. */
export interface SafetyIssue {
  code: SafetyIssueCode;
  assignment_index: number;
  detail: string;
}

/** The result of checking a plan. */
export interface SafetyReport {
  passed: boolean;
  issues: SafetyIssue[];
}

/** Where a figure comes from: an external source, the simulation, or a language model. */
export type Provenance = "real" | "simulated" | "generated";

/** One planned hotspot with how sure the mission is that it is burning. */
export interface TargetFact {
  hotspot_id: number;
  lat: number;
  lon: number;
  source: "firms" | "synthetic";
  // UTC, ISO 8601.
  retrieved_at: string;
  // 0 to 1.
  detection_confidence: number;
  captures: number;
  sensors: SensorType[];
  // 0 to 1: detection and capture confidences combined.
  confidence: number;
  provenance: Provenance;
  confidence_provenance: Provenance;
}

/** One satellite the plan used. */
export interface SatelliteFact {
  satellite_id: number;
  callsign: string;
  sensor_type: SensorType;
  captures: number;
  skipped: number;
  provenance: Provenance;
}

/** One planned capture that was not stored, and why. */
export interface SkippedFact {
  satellite_id: number;
  callsign: string;
  hotspot_id: number;
  // Sim minutes since the sim epoch.
  start_min: number;
  reason: string;
  provenance: Provenance;
}

/** Every figure of the report, built without a model. */
export interface ReportFacts {
  planned: number;
  captured: number;
  skipped_count: number;
  targets: TargetFact[];
  satellites: SatelliteFact[];
  skipped: SkippedFact[];
}

/** The words of the report: written by the model, or by a template if the model failed. */
export interface ReportNarrative {
  summary: string;
  follow_ups: string[];
  source: "llm" | "template";
  model: string | null;
  fallback_reason: string | null;
}

/** The stored report. Reports from before E6.1 have only the first three fields. */
export interface MissionReport {
  summary?: string;
  observations?: number;
  skipped?: number | unknown[];
  facts?: ReportFacts;
  narrative?: ReportNarrative;
}

/** A mission as returned by the API. */
export interface Mission {
  id: number;
  objective: string;
  status: MissionStatus;
  region_bbox: Bbox;
  priority: Priority;
  spec: MissionSpec | null;
  plan: MissionPlan | null;
  safety: SafetyReport | null;
  // Missions reported before E6.1 have only `summary`, `observations` and `skipped`.
  report: MissionReport | null;
  decision_note: string | null;
  // Why the mission failed; null unless its status is `failed`.
  error: string | null;
  // UTC, ISO 8601.
  created_at: string;
  updated_at: string;
  simulated: true;
}

/** Response of GET /missions: newest first. */
export interface MissionListResponse {
  missions: Mission[];
}

/** A stored capture with the satellite callsign and the hotspot position joined in. */
export interface Observation {
  id: number;
  mission_id: number;
  satellite_id: number;
  callsign: string;
  sensor_type: SensorType;
  hotspot_id: number;
  // Degrees.
  hotspot_lat: number;
  hotspot_lon: number;
  // Sim minutes since the sim epoch.
  captured_at_min: number;
  // Ground position of the satellite at capture time, degrees.
  footprint_lat: number;
  footprint_lon: number;
  // Values depend on the sensor, for example { brightness_k } for thermal.
  reading: Record<string, number | boolean>;
  // 0 to 1.
  confidence: number;
  data_size_mb: number;
  simulated: true;
  created_at: string;
}

/** Response of GET /missions/{id}/observations: captures in time order. */
export interface ObservationListResponse {
  observations: Observation[];
}

/** What an audit event records. */
export type AuditKind = "agent_step" | "tool_call" | "human_decision" | "state_change" | "error";

/** One recorded event of a mission, from GET /missions/{id}/audit. */
export interface AuditEvent {
  id: number;
  mission_id: number;
  kind: AuditKind;
  // The agent, the tool, `operator` for a decision, or `system`.
  actor: string;
  summary: string;
  // Details that depend on the kind.
  payload: Record<string, unknown>;
  // UTC, ISO 8601: when it happened.
  created_at: string;
}

/** Response of GET /missions/{id}/audit: events in the order they happened. */
export interface AuditListResponse {
  events: AuditEvent[];
}

/** One event of a mission, as sent on GET /missions/{id}/events. See docs/contracts.md, section 8. */
export type MissionEvent =
  | { type: "status_changed"; at: string; data: { status: MissionStatus; previous?: MissionStatus } }
  | { type: "agent_step"; at: string; data: { agent: string; step: string; summary: string; duration_ms: number } }
  | { type: "tool_call"; at: string; data: { tool: string; arguments: string; duration_ms: number; outcome: string } }
  | { type: "plan_ready"; at: string; data: { plan: MissionPlan; safety: SafetyReport } }
  | { type: "awaiting_approval"; at: string; data: { assignments: number } }
  | { type: "capture"; at: string; data: { observation: Observation } }
  | { type: "report_ready"; at: string; data: { report: Record<string, unknown> } }
  | { type: "error"; at: string; data: { message: string } };

/** Body of POST /missions. */
export interface CreateMissionBody {
  objective: string;
  region_bbox: Bbox;
  priority: Priority;
}

/** Body of POST /missions/{id}/decision. */
export interface DecisionBody {
  decision: "approve" | "reject";
  note?: string;
}
