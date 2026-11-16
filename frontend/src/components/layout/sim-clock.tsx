// Sim clock in the top bar: mono sim time, play and pause, speeds and the Live control.
"use client";

import { Pause, Play } from "lucide-react";
import { useEffect } from "react";

import { formatSimTime } from "@/lib/sim-time";
import { SPEED_OPTIONS, useSimClockStore } from "@/stores/sim-clock";

/** How often the displayed time is refreshed, in milliseconds. */
const TICK_INTERVAL_MS = 200;

const BUTTON =
  "h-6 rounded-control border px-2 font-mono text-[11px] leading-4 outline-none transition-colors duration-[120ms] hover:bg-raised focus-visible:ring-1 focus-visible:ring-signal-select";

/** True when typing or a control owns the space bar, so it must not toggle the clock. */
function spaceBelongsToTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || /^(INPUT|TEXTAREA|SELECT|BUTTON|A)$/.test(target.tagName);
}

/** Sim time with play, pause, speed and Live controls. The space bar toggles play and pause. */
export function SimClock() {
  const simTimeMin = useSimClockStore((state) => state.simTimeMin);
  const speed = useSimClockStore((state) => state.speed);
  const playing = useSimClockStore((state) => state.playing);
  const live = useSimClockStore((state) => state.live);
  const { tick, start, togglePlay, setSpeed, goLive } = useSimClockStore.getState();

  useEffect(() => {
    start();
    tick();
    const timer = setInterval(tick, TICK_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [start, tick]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.code !== "Space" || event.repeat || spaceBelongsToTarget(event.target)) return;
      event.preventDefault();
      togglePlay();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [togglePlay]);

  const running = live || playing;
  const active = "border-ink-1 text-ink-1";
  const idle = "border-line-strong text-ink-2";

  return (
    <div role="group" aria-label="Sim clock" className="flex items-center gap-2">
      <span aria-label="Sim time" className="font-mono text-ink-1">
        {simTimeMin === null ? "SIM --" : formatSimTime(simTimeMin)}
      </span>
      <button
        type="button"
        aria-label={running ? "Pause" : "Play"}
        onClick={togglePlay}
        className="flex size-6 items-center justify-center rounded-control border border-line-strong text-ink-2 outline-none hover:bg-raised hover:text-ink-1 focus-visible:ring-1 focus-visible:ring-signal-select"
      >
        {running ? <Pause size={16} strokeWidth={1.5} /> : <Play size={16} strokeWidth={1.5} />}
      </button>
      <div role="group" aria-label="Speed" className="flex gap-1">
        {SPEED_OPTIONS.map((option) => {
          const selected = !live && playing && speed === option;
          return (
            <button
              key={option}
              type="button"
              aria-pressed={selected}
              onClick={() => setSpeed(option)}
              className={`${BUTTON} ${selected ? active : idle}`}
            >
              {option}×
            </button>
          );
        })}
      </div>
      <button
        type="button"
        aria-pressed={live}
        onClick={() => void goLive()}
        className={`${BUTTON} ${live ? active : idle}`}
      >
        Live
      </button>
    </div>
  );
}
