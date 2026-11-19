// MissionDetail: one mission with its status, sensors, plan, safety result and, if it failed, why.
"use client";

import type { ReactNode } from "react";

import { Panel } from "@/components/ui/panel";
import { ProvenanceTag } from "@/components/ui/provenance-tag";
import { StatusMark } from "@/components/ui/status-mark";
import { formatBbox, formatCreated, MISSION_STATUS, plannerKind, PRIORITY_LABEL } from "@/lib/missions";
import type { Mission } from "@/types/mission";

import { MissionReportView } from "./mission-report";
import { PlanTable } from "./plan-table";
import { SafetyResult } from "./safety-result";

/**
 * Shows `mission`. `asset` names a satellite by its callsign and `target` gives a hotspot's
 * position as text; both come from the fleet and hotspot stores in the page.
 */
export function MissionDetail({
  mission,
  asset,
  target,
}: {
  mission: Mission;
  asset: (satelliteId: number) => string;
  target: (hotspotId: number) => string | undefined;
}) {
  const status = MISSION_STATUS[mission.status];
  const plan = mission.plan;
  return (
    <div className="flex flex-col gap-3 p-3">
      <header className="flex flex-col gap-1.5">
        <div className="flex items-start justify-between gap-3">
          <h2 className="text-[15px] leading-[22px] font-semibold text-ink-1">{mission.objective}</h2>
          <ProvenanceTag kind="simulated" />
        </div>
        <p className="text-[11px] leading-4 text-ink-2">
          <StatusMark tone={status.tone}>{status.label}</StatusMark>
          <span className="ml-3 font-mono">
            Mission {mission.id} · {formatCreated(mission)}
          </span>
        </p>
      </header>

      {mission.status === "failed" && (
        <div role="alert" className="flex flex-col gap-1 border border-line bg-panel px-3 py-2">
          <StatusMark tone="alert">Mission failed</StatusMark>
          <p className="text-ink-2">{mission.error ?? "No reason was recorded."}</p>
        </div>
      )}

      <dl className="grid grid-cols-3 gap-x-4 gap-y-2 border border-line bg-panel px-3 py-2">
        <Fact label="Region">{formatBbox(mission.region_bbox)}</Fact>
        <Fact label="Priority">{PRIORITY_LABEL[mission.priority]}</Fact>
        <Fact label="Sensors">
          {mission.spec ? mission.spec.required_capabilities.join(", ") : "Not chosen yet"}
        </Fact>
        {mission.decision_note && <Fact label="Decision note">{mission.decision_note}</Fact>}
        {/* A report with facts has its own panel below; older reports are one line. */}
        {mission.report?.summary && !mission.report.facts && (
          <Fact label="Report">{mission.report.summary}</Fact>
        )}
      </dl>

      {mission.report?.facts && (
        <MissionReportView facts={mission.report.facts} narrative={mission.report.narrative} />
      )}

      {plan ? (
        <Panel label="Plan" action={<ProvenanceTag kind={plannerKind(plan.planner)} />}>
          <p className="px-3 py-2 text-ink-2">{plan.summary}</p>
          <PlanTable assignments={plan.assignments} asset={asset} target={target} />
          {mission.safety && (
            <SafetyResult report={mission.safety} assignments={plan.assignments} asset={asset} />
          )}
        </Panel>
      ) : (
        mission.status !== "failed" && (
          <p className="text-ink-2">
            {mission.status === "planning"
              ? "The agents are planning. The plan appears here when it is ready."
              : "There is no plan yet."}
          </p>
        )
      )}
    </div>
  );
}

/** A small label over a mono value, for the facts block. */
function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-[11px] leading-4 text-ink-2">{label}</dt>
      <dd className="font-mono text-ink-1">{children}</dd>
    </div>
  );
}
