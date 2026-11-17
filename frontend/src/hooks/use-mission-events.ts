// Hook that follows the open mission on its server-sent event stream and feeds the mission store.
"use client";

import { useEffect } from "react";

import { missionEventsUrl } from "@/lib/api";
import { isEndState } from "@/lib/missions";
import { useMissionStore } from "@/stores/missions";
import type { MissionEvent } from "@/types/mission";

/**
 * Opens `GET /missions/{id}/events` for the open mission and applies each event to the store.
 * The stream starts with what is already stored, so a reconnect after a dropped connection
 * fills any gap by itself (the browser reconnects on its own). While it is connected the
 * 2-second refresh stands down; if it fails for good, that refresh takes over again.
 */
export function useMissionEvents(): void {
  const openId = useMissionStore((state) => state.openId);

  useEffect(() => {
    // Some environments have no EventSource; the 2-second refresh does the work there.
    if (openId === null || typeof EventSource === "undefined") return undefined;
    const { applyEvent, setStreaming } = useMissionStore.getState();
    const source = new EventSource(missionEventsUrl(openId));

    source.onopen = () => setStreaming(true);
    source.onmessage = (message: MessageEvent<string>) => {
      const event = JSON.parse(message.data) as MissionEvent;
      applyEvent(openId, event);
      // The server closes the stream after a terminal status; without this the browser would
      // open it again and again.
      if (event.type === "status_changed" && isEndState(event.data.status)) {
        source.close();
        setStreaming(false);
      }
    };
    source.onerror = () => {
      // The browser retries while the stream is connecting; once it is closed for good (an
      // unknown mission, a server error) only the 2-second refresh is left.
      setStreaming(false);
    };

    return () => {
      source.close();
      setStreaming(false);
    };
  }, [openId]);
}
