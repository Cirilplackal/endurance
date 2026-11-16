// Hotspot inspector: where a fire is, how bright, how sure, when seen, and where the data came from.
"use client";

import { KeyValue } from "@/components/ui/key-value";
import { Panel } from "@/components/ui/panel";
import { ProvenanceTag } from "@/components/ui/provenance-tag";
import { hotspotFacts, sourceLabel } from "@/lib/hotspot-entities";
import { useHotspotStore } from "@/stores/hotspots";
import type { Hotspot } from "@/types/hotspot";

/** Details of one hotspot, with a back control that returns to the fleet. */
export function HotspotInspector({ hotspot, onBack }: { hotspot: Hotspot; onBack: () => void }) {
  return (
    <Panel
      label="Hotspot"
      action={
        hotspot.source === "firms" ? (
          <ProvenanceTag kind="real" source={sourceLabel(hotspot)} />
        ) : (
          <ProvenanceTag kind="simulated" />
        )
      }
    >
      <div className="flex flex-col gap-3 p-3">
        <button
          type="button"
          onClick={onBack}
          className="self-start rounded-control text-ink-2 outline-none hover:text-ink-1 focus-visible:ring-1 focus-visible:ring-signal-select"
        >
          Back to fleet
        </button>
        <p className="text-[15px] leading-[22px] font-semibold">Hotspot {hotspot.id}</p>
        <dl>
          {hotspotFacts(hotspot).map((fact) => (
            <KeyValue key={fact.label} label={fact.label}>
              {fact.value}
            </KeyValue>
          ))}
          <KeyValue label="Source">{sourceLabel(hotspot)}</KeyValue>
        </dl>
      </div>
    </Panel>
  );
}

/** The selected hotspot from the store, or nothing. */
export function SelectedHotspotInspector() {
  const hotspot = useHotspotStore((state) => state.hotspots?.find((h) => h.id === state.selectedHotspotId));
  const select = useHotspotStore((state) => state.select);
  if (!hotspot) return null;
  return <HotspotInspector hotspot={hotspot} onBack={() => select(null)} />;
}
