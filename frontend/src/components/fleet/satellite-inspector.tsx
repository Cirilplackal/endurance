// Satellite inspector: sensor, orbit, battery and storage of the selected satellite.
"use client";

import { KeyValue } from "@/components/ui/key-value";
import { Meter } from "@/components/ui/meter";
import { StatusMark } from "@/components/ui/status-mark";
import type { FleetSatellite } from "@/types/fleet";

import { SATELLITE_STATUS } from "./status-tone";

/** Details of one satellite, with a back control that returns to the list. */
export function SatelliteInspector({
  satellite,
  onBack,
}: {
  satellite: FleetSatellite;
  onBack: () => void;
}) {
  const status = SATELLITE_STATUS[satellite.status];
  return (
    <div className="flex flex-col gap-3 p-3">
      <button
        type="button"
        onClick={onBack}
        className="self-start rounded-control text-ink-2 outline-none hover:text-ink-1 focus-visible:ring-1 focus-visible:ring-signal-select"
      >
        Back to fleet
      </button>
      <div>
        <p className="text-[15px] leading-[22px] font-semibold">{satellite.name}</p>
        <p className="font-mono text-ink-2">{satellite.callsign}</p>
      </div>
      <dl>
        <KeyValue label="Status">
          <StatusMark tone={status.tone}>{status.label}</StatusMark>
        </KeyValue>
        <KeyValue label="Sensor">{satellite.sensor_type}</KeyValue>
        <KeyValue label="Inclination">{satellite.inclination_deg}°</KeyValue>
        <KeyValue label="Period">{satellite.period_min} min</KeyValue>
      </dl>
      <Level label="Battery" pct={satellite.battery_pct} battery />
      <Level label="Storage" pct={satellite.storage_pct} />
    </div>
  );
}

/** A label, a mono percentage and a meter. */
function Level({ label, pct, battery = false }: { label: string; pct: number; battery?: boolean }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="flex justify-between">
        <span className="text-ink-2">{label}</span>
        <span className="font-mono">{Math.round(pct)}%</span>
      </span>
      <Meter value={pct} label={label} battery={battery} />
    </div>
  );
}
