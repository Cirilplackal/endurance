// Overview page: the globe fills the space beside the rail; the fleet, or the selected hotspot, sits in the inspector column.
import { GlobeView } from "@/components/globe/globe-view";
import { InspectorColumn } from "@/components/layout/inspector-column";

/** The Overview module's landing page. */
export default function OverviewPage() {
  return (
    <div className="grid h-full grid-cols-[1fr_288px]">
      <GlobeView />
      <aside aria-label="Inspector" className="overflow-auto border-l border-line bg-canvas p-3">
        <InspectorColumn />
      </aside>
    </div>
  );
}
