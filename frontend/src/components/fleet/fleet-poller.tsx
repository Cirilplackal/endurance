// FleetPoller: mounts the 5-second fleet refresh once for the whole app. Renders nothing.
"use client";

import { useFleetPolling } from "@/hooks/use-fleet-polling";

/** Keeps the fleet store fresh while the app is open. */
export function FleetPoller() {
  useFleetPolling();
  return null;
}
