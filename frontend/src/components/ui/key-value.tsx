// KeyValue: a label in `ink-2` on the left, a mono value on the right, with a faint divider.
import type { ReactNode } from "react";

/** One labelled value row. */
export function KeyValue({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 border-b border-line-faint py-1.5 last:border-b-0">
      <dt className="text-ink-2">{label}</dt>
      <dd className="font-mono text-ink-1">{children}</dd>
    </div>
  );
}
