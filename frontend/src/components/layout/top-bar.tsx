// Top bar, 40 px: wordmark and breadcrumb. Sim clock, speed and link status arrive later.
"use client";

import { usePathname } from "next/navigation";

import { findModule } from "@/lib/modules";

/** The bar across the top of every page. */
export function TopBar() {
  const pathname = usePathname();
  const current = findModule(pathname);

  return (
    <header className="col-span-2 flex items-center gap-4 border-b border-line bg-panel px-4">
      <span className="text-[12px] leading-[16px] font-semibold tracking-[0.18em]">
        ENDURANCE
      </span>
      {current && (
        <nav aria-label="Breadcrumb" className="text-ink-2">
          {current.label}
        </nav>
      )}
    </header>
  );
}
