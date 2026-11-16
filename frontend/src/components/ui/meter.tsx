// Meter: a 2 px bar, white on `line`; a battery meter turns amber at 30% and red below 10%.

/** Colour class for a battery level in percent: alert below 10, warn from 10 to 30, else white. */
export function batteryFillClass(pct: number): string {
  if (pct < 10) return "bg-signal-alert";
  if (pct <= 30) return "bg-signal-warn";
  return "bg-ink-1";
}

/** A 2 px level bar for a percentage (0-100). `battery` switches on the warning colours. */
export function Meter({
  value,
  label,
  battery = false,
}: {
  value: number;
  label: string;
  battery?: boolean;
}) {
  const pct = Math.min(100, Math.max(0, value));
  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={pct}
      className="h-0.5 w-full bg-line"
    >
      <div
        data-testid="meter-fill"
        className={`h-full ${battery ? batteryFillClass(pct) : "bg-ink-1"}`}
        style={{ width: `${pct}%` }}
      />
    </div>
  );
}
