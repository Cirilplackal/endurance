// Maps a satellite status to the tone and text of its StatusMark.
import type { StatusTone } from "@/components/ui/status-mark";
import type { SatelliteStatus } from "@/types/fleet";

/** Tone and label shown for each satellite status. */
export const SATELLITE_STATUS: Record<SatelliteStatus, { tone: StatusTone; label: string }> = {
  available: { tone: "ok", label: "Available" },
  tasked: { tone: "neutral", label: "Tasked" },
  offline: { tone: "alert", label: "Offline" },
};
