// MissionAudit: every recorded event of a mission as a table; a row opens to show its payload.
"use client";

import { useState } from "react";

import { Panel } from "@/components/ui/panel";
import { formatAuditTime } from "@/lib/mission-events";
import type { AuditEvent, AuditKind } from "@/types/mission";

/** How each kind is written in the Kind column. */
const KIND_LABEL: Record<AuditKind, string> = {
  agent_step: "Agent step",
  tool_call: "Tool call",
  human_decision: "Decision",
  state_change: "State change",
  error: "Error",
};

const HEADER = "h-7 px-3 font-normal";

/** One event row and, when open, its payload as formatted JSON. */
function AuditRow({ event }: { event: AuditEvent }) {
  const [open, setOpen] = useState(false);
  const payloadId = `audit-payload-${event.id}`;
  return (
    <>
      <tr className="border-t border-line-faint align-top">
        <td className="px-3 py-1.5 whitespace-nowrap">
          <button
            type="button"
            aria-expanded={open}
            aria-controls={open ? payloadId : undefined}
            onClick={() => setOpen((value) => !value)}
            className="rounded-control font-mono text-ink-1 outline-none hover:text-signal-select focus-visible:ring-1 focus-visible:ring-signal-select"
          >
            {formatAuditTime(event.created_at)}
          </button>
        </td>
        <td className="px-3 py-1.5 whitespace-nowrap text-ink-2">{KIND_LABEL[event.kind]}</td>
        <td className="px-3 py-1.5 font-mono whitespace-nowrap text-ink-1">{event.actor}</td>
        <td className="px-3 py-1.5 text-ink-1">{event.summary}</td>
      </tr>
      {open && (
        <tr id={payloadId} className="bg-canvas">
          <td colSpan={4} className="px-3 py-2">
            <pre className="overflow-x-auto font-mono text-[11px] leading-4 text-ink-2">
              {JSON.stringify(event.payload, null, 2)}
            </pre>
          </td>
        </tr>
      )}
    </>
  );
}

/**
 * The audit trail of the open mission. Times are mono UTC to the millisecond. Before anything is
 * recorded it says so in one line.
 */
export function MissionAudit({ events }: { events: readonly AuditEvent[] }) {
  return (
    <Panel label="Audit trail">
      {events.length === 0 ? (
        <p className="px-3 py-2 text-ink-2">Nothing has been recorded for this mission yet.</p>
      ) : (
        <div className="overflow-x-auto">
          <table aria-label="Audit events" className="w-full border-collapse text-left">
            <thead>
              <tr className="text-[11px] leading-4 text-ink-3">
                <th scope="col" className={HEADER}>
                  Time (UTC)
                </th>
                <th scope="col" className={HEADER}>
                  Kind
                </th>
                <th scope="col" className={HEADER}>
                  Actor
                </th>
                <th scope="col" className={HEADER}>
                  Summary
                </th>
              </tr>
            </thead>
            <tbody>
              {events.map((event) => (
                <AuditRow key={event.id} event={event} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}
