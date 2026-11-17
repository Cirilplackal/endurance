// What the Missions page shows for a mission: status marks, labels, issue sentences and formats.
import type { StatusTone } from "@/components/ui/status-mark";
import { formatUtc } from "@/lib/hotspot-entities";
import type { Bbox } from "@/types/hotspot";
import type { Mission, MissionStatus, Priority, SafetyIssue, SafetyIssueCode } from "@/types/mission";

/** Tone and text of each status mark. */
export const MISSION_STATUS: Record<MissionStatus, { tone: StatusTone; label: string }> = {
  draft: { tone: "neutral", label: "Draft" },
  planning: { tone: "neutral", label: "Planning" },
  awaiting_approval: { tone: "warn", label: "Awaiting approval" },
  executing: { tone: "neutral", label: "Executing" },
  completed: { tone: "ok", label: "Completed" },
  rejected: { tone: "neutral", label: "Rejected" },
  failed: { tone: "alert", label: "Failed" },
};

/** Text shown for each priority. */
export const PRIORITY_LABEL: Record<Priority, string> = {
  low: "Low",
  normal: "Normal",
  high: "High",
};

/** Short name of each safety rule, shown before the backend sentence. */
export const ISSUE_TITLE: Record<SafetyIssueCode, string> = {
  capability_mismatch: "Wrong sensor",
  low_battery: "Battery too low",
  storage_full: "Storage full",
  satellite_unavailable: "Satellite unavailable",
  no_pass: "No pass at that time",
};

/** Whether a mission can no longer change on its own. */
export function isEndState(status: MissionStatus): boolean {
  return status === "completed" || status === "rejected" || status === "failed";
}

/** Whether the operator may approve: a plan exists and it passed the safety check. */
export function canApprove(mission: Mission): boolean {
  return (
    mission.status === "awaiting_approval" &&
    mission.plan !== null &&
    mission.plan.assignments.length > 0 &&
    mission.safety?.passed === true
  );
}

/** The tag kind for who made a plan. */
export function plannerKind(planner: "llm" | "greedy_fallback"): "generated" | "rule-based" {
  return planner === "llm" ? "generated" : "rule-based";
}

/** One safety issue as a plain sentence: the assignment, the rule, and the backend detail. */
export function describeIssue(
  issue: SafetyIssue,
  asset: (satelliteId: number) => string,
  satelliteIdOf: (assignmentIndex: number) => number | undefined,
): string {
  const satelliteId = satelliteIdOf(issue.assignment_index);
  const who = satelliteId === undefined ? "" : ` (${asset(satelliteId)})`;
  return `Assignment ${issue.assignment_index + 1}${who}: ${ISSUE_TITLE[issue.code]}. ${issue.detail}`;
}

/** Formats a region as `W -123.5 S 38.5 E -120.5 N 41.5`, in degrees. */
export function formatBbox(bbox: Bbox): string {
  const [west, south, east, north] = bbox;
  return `W ${west} S ${south} E ${east} N ${north}`;
}

/** Formats a created-at time as `2026-11-16 09:42Z` (UTC). */
export function formatCreated(mission: Mission): string {
  return formatUtc(mission.created_at);
}
