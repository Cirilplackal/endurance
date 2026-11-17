// MissionsWorkspace: the Missions page. Form and list on the left, the globe and the open mission beside them.
"use client";

import { useCallback, useEffect } from "react";

import { GlobeView } from "@/components/globe/globe-view";
import { formatLatLon } from "@/lib/globe-entities";
import { canApprove } from "@/lib/missions";
import { useMissionEvents } from "@/hooks/use-mission-events";
import { useMissionPolling } from "@/hooks/use-mission-polling";
import { useFleetStore } from "@/stores/fleet";
import { useHotspotStore } from "@/stores/hotspots";
import { selectOpenMission, useMissionStore } from "@/stores/missions";

import { ApprovalBar } from "./approval-bar";
import { MissionDetail } from "./mission-detail";
import { MissionForm } from "./mission-form";
import { MissionList } from "./mission-list";

/** The Missions module: create a mission, follow it, read its plan and approve or reject it. */
export function MissionsWorkspace() {
  useMissionPolling();
  useMissionEvents();

  const missions = useMissionStore((state) => state.missions);
  const openId = useMissionStore((state) => state.openId);
  const busy = useMissionStore((state) => state.busy);
  const error = useMissionStore((state) => state.error);
  const actionError = useMissionStore((state) => state.actionError);
  const open = useMissionStore((state) => state.open);
  const create = useMissionStore((state) => state.create);
  const decide = useMissionStore((state) => state.decide);
  const mission = useMissionStore(selectOpenMission);
  const satellites = useFleetStore((state) => state.fleet?.satellites);
  const hotspots = useHotspotStore((state) => state.hotspots);

  // The outline and targets belong to this page, so leaving it closes the mission.
  useEffect(() => () => open(null), [open]);

  const asset = useCallback(
    (satelliteId: number) =>
      satellites?.find((satellite) => satellite.id === satelliteId)?.callsign ?? `SAT ${satelliteId}`,
    [satellites],
  );
  const target = useCallback(
    (hotspotId: number) => {
      const hotspot = hotspots?.find((h) => h.id === hotspotId);
      return hotspot ? formatLatLon(hotspot.lat, hotspot.lon) : undefined;
    },
    [hotspots],
  );

  const awaiting = mission?.status === "awaiting_approval" && mission.plan !== null;

  return (
    <div className="grid h-full grid-cols-[320px_1fr]">
      <aside aria-label="Missions" className="flex min-h-0 flex-col gap-3 overflow-auto border-r border-line bg-canvas p-3">
        <MissionForm onSubmit={create} busy={busy} error={actionError} />
        <MissionList missions={missions} openId={openId} error={error} onOpen={open} />
      </aside>

      <div className="flex min-h-0 min-w-0 flex-col">
        {/* The detail below has a fixed height, so the globe never resizes after it frames a region. */}
        <div className="min-h-[240px] flex-1">
          <GlobeView />
        </div>
        <section
          aria-label="Mission detail"
          className="h-[42%] shrink-0 overflow-auto border-t border-line bg-canvas"
        >
          {mission ? (
            <MissionDetail mission={mission} asset={asset} target={target} />
          ) : (
            <p className="p-3 text-ink-2">
              {openId === null
                ? "Select a mission, or create one, to see its plan."
                : "Loading the mission…"}
            </p>
          )}
        </section>
        {awaiting && mission.plan && (
          <ApprovalBar
            summary={mission.plan.summary}
            blockedReason={
              canApprove(mission) ? null : "The safety check failed, so this plan cannot be approved."
            }
            busy={busy}
            onApprove={() => void decide("approve")}
            onReject={(note) => void decide("reject", note)}
          />
        )}
      </div>
    </div>
  );
}
