// MissionList: the missions, newest first, each with its status and creation time.
"use client";

import { Panel } from "@/components/ui/panel";
import { StatusMark } from "@/components/ui/status-mark";
import { formatCreated, MISSION_STATUS } from "@/lib/missions";
import type { Mission } from "@/types/mission";

/** One row per mission; clicking a row calls `onOpen` with its ID. */
export function MissionList({
  missions,
  openId,
  error,
  onOpen,
}: {
  missions: Mission[] | null;
  openId: number | null;
  error: string | null;
  onOpen: (id: number) => void;
}) {
  return (
    <Panel label="Missions">
      {error && (
        <p role="alert" className="border-b border-line-faint px-3 py-2 text-[11px] leading-4 text-signal-alert">
          {error}
        </p>
      )}
      {missions === null ? (
        !error && <p className="px-3 py-2 text-ink-2">Loading the missions…</p>
      ) : missions.length === 0 ? (
        <p className="px-3 py-2 text-ink-2">No missions yet. Create one above.</p>
      ) : (
        <ul>
          {missions.map((mission) => {
            const status = MISSION_STATUS[mission.status];
            return (
              <li key={mission.id} className="border-b border-line-faint last:border-b-0">
                <button
                  type="button"
                  aria-pressed={mission.id === openId}
                  onClick={() => onOpen(mission.id)}
                  className="flex w-full flex-col gap-1 px-3 py-2 text-left outline-none transition-colors duration-[120ms] hover:bg-raised focus-visible:ring-1 focus-visible:ring-signal-select focus-visible:ring-inset aria-pressed:bg-raised"
                >
                  <span className="truncate text-ink-1">{mission.objective}</span>
                  <span className="flex items-center justify-between gap-2 text-[11px] leading-4 text-ink-2">
                    <StatusMark tone={status.tone}>{status.label}</StatusMark>
                    <span className="font-mono">
                      #{mission.id} · {formatCreated(mission)}
                    </span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </Panel>
  );
}
