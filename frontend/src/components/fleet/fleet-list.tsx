// Fleet list: one row per satellite with callsign, name, status, battery and storage.
"use client";

import { Meter } from "@/components/ui/meter";
import { StatusMark } from "@/components/ui/status-mark";
import type { FleetSatellite } from "@/types/fleet";

import { SATELLITE_STATUS } from "./status-tone";

/** Rows for the given satellites; clicking a row calls `onSelect` with its id. */
export function FleetList({
  satellites,
  selectedId,
  onSelect,
}: {
  satellites: FleetSatellite[];
  selectedId: number | null;
  onSelect: (id: number) => void;
}) {
  return (
    <ul>
      {satellites.map((sat) => {
        const status = SATELLITE_STATUS[sat.status];
        return (
          <li key={sat.id} className="border-b border-line-faint last:border-b-0">
            <button
              type="button"
              aria-pressed={sat.id === selectedId}
              onClick={() => onSelect(sat.id)}
              className="flex w-full flex-col gap-1.5 px-3 py-2 text-left outline-none transition-colors duration-[120ms] hover:bg-raised focus-visible:ring-1 focus-visible:ring-signal-select focus-visible:ring-inset aria-pressed:bg-raised"
            >
              <span className="flex items-center justify-between gap-2">
                <span>
                  <span className="font-mono text-ink-1">{sat.callsign}</span>
                  <span className="ml-2 text-ink-2">{sat.name}</span>
                </span>
                <span className="text-[11px] leading-4 text-ink-2">
                  <StatusMark tone={status.tone}>{status.label}</StatusMark>
                </span>
              </span>
              <span className="grid grid-cols-2 gap-3 text-[11px] leading-4 text-ink-2">
                <LevelRow label="Battery" pct={sat.battery_pct} battery />
                <LevelRow label="Storage" pct={sat.storage_pct} />
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/** A label, a mono percentage and a meter. */
function LevelRow({ label, pct, battery = false }: { label: string; pct: number; battery?: boolean }) {
  return (
    <span className="flex flex-col gap-1">
      <span className="flex justify-between">
        <span>{label}</span>
        <span className="font-mono text-ink-1">{Math.round(pct)}%</span>
      </span>
      <Meter value={pct} label={label} battery={battery} />
    </span>
  );
}
