// Inspector column: shows the selected hotspot, or the fleet panel when no hotspot is selected.
"use client";

import { FleetPanel } from "@/components/fleet/fleet-panel";
import { SelectedHotspotInspector } from "@/components/hotspots/hotspot-inspector";
import { useHotspotStore } from "@/stores/hotspots";

/** The content of the right-hand column on the Overview page. */
export function InspectorColumn() {
  const hotspotSelected = useHotspotStore((state) =>
    state.hotspots?.some((h) => h.id === state.selectedHotspotId),
  );
  return hotspotSelected ? <SelectedHotspotInspector /> : <FleetPanel />;
}
