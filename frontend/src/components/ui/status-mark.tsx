// StatusMark: a 6 px square in a signal colour followed by plain text.
import type { ReactNode } from "react";

/** Signal colour of a mark; `neutral` is grey, for states that are neither good nor bad. */
export type StatusTone = "ok" | "warn" | "alert" | "neutral";

const TONE_CLASS: Record<StatusTone, string> = {
  ok: "bg-signal-ok",
  warn: "bg-signal-warn",
  alert: "bg-signal-alert",
  neutral: "bg-ink-3",
};

/** A status square plus its text. */
export function StatusMark({ tone, children }: { tone: StatusTone; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span aria-hidden data-tone={tone} className={`size-1.5 ${TONE_CLASS[tone]}`} />
      <span>{children}</span>
    </span>
  );
}
