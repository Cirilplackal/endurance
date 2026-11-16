// Panel: a `panel` surface with a 1 px border and an 11 px label as its header.
import type { ReactNode } from "react";

/** A bordered surface. `action` sits at the right of the header. */
export function Panel({
  label,
  action,
  children,
}: {
  label: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section aria-label={label} className="flex flex-col border border-line bg-panel">
      <header className="flex h-7 items-center justify-between border-b border-line px-3">
        <h2 className="text-[11px] leading-4 text-ink-2">{label}</h2>
        {action}
      </header>
      {children}
    </section>
  );
}
