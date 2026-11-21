// What the mission timeline shows for each event: a key to drop repeats, a time and one line of text.
import { MISSION_STATUS } from "@/lib/missions";
import type { MissionEvent } from "@/types/mission";

/**
 * Returns what the event says happened, so a snapshot that comes again after a reconnect does not
 * list it twice. Agent steps and tool calls have no stored twin, so they are told apart by time.
 */
export function eventKey(event: MissionEvent): string {
  switch (event.type) {
    case "status_changed":
      return `status:${event.data.status}`;
    case "capture":
      return `capture:${event.data.observation.id}`;
    case "agent_step":
      return `step:${event.at}:${event.data.step}`;
    case "tool_call":
      return `tool:${event.at}:${event.data.tool}`;
    default:
      return event.type;
  }
}

/** Returns `hh:mm:ssZ` (UTC) for an ISO 8601 time, or the text itself if it is not a time. */
export function formatEventTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return `${date.toISOString().slice(11, 19)}Z`;
}

/** Returns `hh:mm:ss.mmmZ` (UTC) for an ISO 8601 time, or the text itself if it is not a time. */
export function formatAuditTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return `${date.toISOString().slice(11, 23)}Z`;
}

/** Returns a duration in milliseconds as `240 ms`, or `12.1 s` from one second up. */
function duration(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${Math.round(ms)} ms`;
}

/** Returns one line of plain text for an event. */
export function describeEvent(event: MissionEvent): string {
  switch (event.type) {
    case "status_changed": {
      const now = MISSION_STATUS[event.data.status].label;
      const before = event.data.previous ? MISSION_STATUS[event.data.previous].label : null;
      return before ? `Status ${before} → ${now}` : `Status ${now}`;
    }
    case "agent_step":
      return `${event.data.agent}: ${event.data.summary} (${duration(event.data.duration_ms)})`;
    case "tool_call":
      return `Tool ${event.data.tool}: ${event.data.outcome} (${duration(event.data.duration_ms)})`;
    case "plan_ready":
      return `Plan ready: ${event.data.plan.assignments.length} assignments, safety ${
        event.data.safety.passed ? "passed" : "failed"
      }`;
    case "awaiting_approval":
      return `Waiting for approval of ${event.data.assignments} assignments`;
    case "capture": {
      const capture = event.data.observation;
      return `Captured hotspot ${capture.hotspot_id}: ${capture.callsign}, ${capture.sensor_type}`;
    }
    case "report_ready":
      return "Report ready";
    case "error":
      return `Error: ${event.data.message}`;
  }
}
