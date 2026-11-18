// The Replay control over the globe: plays the open mission's captures back on the display clock.
"use client";

import { Button } from "@/components/ui/button";
import { useMissionStore } from "@/stores/missions";

/**
 * A "Replay" button, shown only while the open mission has stored captures. It sets the display
 * sim clock to just before the first capture and plays on; Pause, speed and Live in the top bar
 * work as usual, and Live ends the replay.
 */
export function ReplayControl() {
  const captures = useMissionStore((state) =>
    state.openId === null ? 0 : (state.observations[state.openId]?.length ?? 0),
  );
  const startReplay = useMissionStore((state) => state.startReplay);

  if (captures === 0) return null;
  return (
    <Button onClick={startReplay} aria-label="Replay captures">
      Replay
    </Button>
  );
}
