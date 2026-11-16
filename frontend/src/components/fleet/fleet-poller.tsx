// FleetPoller: mounts the fleet (5 s) and hotspot (60 s) refreshes once for the whole app. Renders nothing.
"use client";

import { useFleetPolling } from "@/hooks/use-fleet-polling";
import { useHotspotPolling } from "@/hooks/use-hotspot-polling";

/** Keeps the fleet and hotspot stores fresh while the app is open. */
export function FleetPoller() {
  useFleetPolling();
  useHotspotPolling();
  return null;
}
