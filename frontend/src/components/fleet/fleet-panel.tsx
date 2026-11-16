// Fleet panel: the inspector column's content, either the fleet list or one satellite.
"use client";

import { Panel } from "@/components/ui/panel";
import { ProvenanceTag } from "@/components/ui/provenance-tag";
import { useFleetStore } from "@/stores/fleet";

import { FleetList } from "./fleet-list";
import { SatelliteInspector } from "./satellite-inspector";

/** Shows the fleet list, the selected satellite, a loading line or an error with a retry control. */
export function FleetPanel() {
  const fleet = useFleetStore((state) => state.fleet);
  const error = useFleetStore((state) => state.error);
  const selectedId = useFleetStore((state) => state.selectedSatelliteId);
  const select = useFleetStore((state) => state.select);
  const refresh = useFleetStore((state) => state.refresh);

  if (error) {
    return (
      <Panel label="Fleet">
        <div className="flex flex-col items-start gap-2 p-3">
          <p role="alert" className="text-ink-2">
            {error}
          </p>
          <button
            type="button"
            onClick={() => void refresh()}
            className="rounded-control border border-line-strong px-2 py-1 text-[12px] leading-4 font-medium outline-none hover:bg-raised focus-visible:ring-1 focus-visible:ring-signal-select"
          >
            Retry
          </button>
        </div>
      </Panel>
    );
  }
  if (!fleet) {
    return (
      <Panel label="Fleet">
        <p className="p-3 text-ink-2">Loading the fleet…</p>
      </Panel>
    );
  }

  const selected = fleet.satellites.find((sat) => sat.id === selectedId);
  if (selected) {
    return (
      <Panel label="Satellite" action={<ProvenanceTag kind="simulated" />}>
        <SatelliteInspector satellite={selected} onBack={() => select(null)} />
      </Panel>
    );
  }
  return (
    <Panel label="Fleet" action={<ProvenanceTag kind="simulated" />}>
      <FleetList satellites={fleet.satellites} selectedId={selectedId} onSelect={select} />
    </Panel>
  );
}
