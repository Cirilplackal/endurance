// GlobeView: the 3D globe that fills the space beside the rail.
// It only reserves the area; the Cesium scene loads in the browser, never on the server.
"use client";

import dynamic from "next/dynamic";

import { ProvenanceTag } from "@/components/ui/provenance-tag";

import { GlobeStatusLine } from "./globe-status-line";
import { ReplayControl } from "./replay-control";

const GlobeScene = dynamic(() => import("./globe-scene"), { ssr: false });

/** The globe area on the `canvas` background. Fills its parent. */
export function GlobeView() {
  return (
    <div role="region" aria-label="Globe" className="relative h-full w-full overflow-hidden bg-canvas">
      <GlobeScene />
      <div className="pointer-events-none absolute top-3 left-3 flex items-center gap-3">
        <ProvenanceTag kind="simulated" />
        <GlobeStatusLine />
      </div>
      <div className="absolute top-3 right-3">
        <ReplayControl />
      </div>
    </div>
  );
}
