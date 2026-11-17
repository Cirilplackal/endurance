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
  report: { summary?: string; observations?: number } | null;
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
