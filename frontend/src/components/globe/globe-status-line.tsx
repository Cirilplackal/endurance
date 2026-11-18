// The count line on the globe: how many assets, hotspots and observed hotspots are shown, or a dash if unknown.
"use client";

import { useMemo } from "react";

import { firstCaptureByHotspot, observedCount } from "@/lib/mission-entities";
import { useFleetStore } from "@/stores/fleet";
import { useHotspotStore } from "@/stores/hotspots";
import { useMissionStore } from "@/stores/missions";
import { useSimClockStore } from "@/stores/sim-clock";

/** Returns the count line text, for example `4 assets · 56 hotspots · 3 observed`; unknown counts read `–`. */
export function countLine(
  assets: number | null,
  hotspots: number | null,
  observed: number | null,
): string {
  return `${assets ?? "–"} assets · ${hotspots ?? "–"} hotspots · ${observed ?? "–"} observed`;
}

/** "N assets · N hotspots · N observed" in the mono font, over the globe. */
export function GlobeStatusLine() {
  const assets = useFleetStore((state) => state.fleet?.satellites.length ?? null);
  const hotspots = useHotspotStore((state) => state.hotspots);
  const openCaptures = useMissionStore((state) =>
    state.openId === null ? undefined : state.observations[state.openId],
  );
  const replaying = useMissionStore(
    (state) => state.replayId !== null && state.replayId === state.openId,
  );
  // During a replay the count follows the display clock, so a hotspot counts once it is captured.
  const clockMin = useSimClockStore((state) => (replaying ? state.simTimeMin : null));

  const observed = useMemo(
    () =>
      hotspots === null
        ? null
        : observedCount(hotspots, firstCaptureByHotspot(openCaptures ?? []), clockMin),
    [hotspots, openCaptures, clockMin],
  );

  return (
    <span className="font-mono text-[11px] leading-4 text-ink-2">
      {countLine(assets, hotspots?.length ?? null, observed)}
    </span>
  );
}
