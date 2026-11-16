// Overview page: the globe fills the space beside the rail; the fleet sits in the inspector column.
import { FleetPanel } from "@/components/fleet/fleet-panel";
import { GlobeView } from "@/components/globe/globe-view";

/** The Overview module's landing page. */
export default function OverviewPage() {
  return (
    <div className="grid h-full grid-cols-[1fr_288px]">
      <GlobeView />
      <aside aria-label="Inspector" className="overflow-auto border-l border-line bg-canvas p-3">
        <FleetPanel />
      </aside>
    </div>
  );
}
