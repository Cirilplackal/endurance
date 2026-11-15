// Icon rail, 44 px: one icon per module, with a 2 px white bar marking the active one.
"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { findModule, MODULES } from "@/lib/modules";

/** The vertical module navigation on the left edge. */
export function IconRail() {
  const pathname = usePathname();
  const current = findModule(pathname);

  return (
    <nav aria-label="Modules" className="flex flex-col border-r border-line bg-panel py-2">
      {MODULES.map((module) => {
        const active = module === current;
        const Icon = module.icon;
        return (
          <Link
            key={module.href}
            href={module.href}
            aria-label={module.label}
            aria-current={active ? "page" : undefined}
            title={module.label}
            className={`relative flex h-[34px] items-center justify-center outline-none transition-colors duration-[120ms] hover:bg-raised hover:text-ink-1 focus-visible:ring-1 focus-visible:ring-signal-select focus-visible:ring-inset ${
              active ? "text-ink-1" : "text-ink-3"
            }`}
          >
            {active && <span aria-hidden className="absolute inset-y-0 left-0 w-0.5 bg-ink-1" />}
            <Icon size={16} strokeWidth={1.5} aria-hidden />
          </Link>
        );
      })}
    </nav>
  );
}
