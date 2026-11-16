// Top bar, 40 px: wordmark, breadcrumb, sim clock and link status.
"use client";

import { usePathname } from "next/navigation";

import { SimClock } from "@/components/layout/sim-clock";
import { StatusMark, type StatusTone } from "@/components/ui/status-mark";
import { findModule } from "@/lib/modules";
import { useFleetStore, type LinkStatus } from "@/stores/fleet";

const LINK_MARK: Record<LinkStatus, { tone: StatusTone; text: string }> = {
  checking: { tone: "neutral", text: "Checking link" },
  nominal: { tone: "ok", text: "Link nominal" },
  down: { tone: "alert", text: "Link down" },
};

/** The bar across the top of every page. */
export function TopBar() {
  const pathname = usePathname();
  const current = findModule(pathname);
  const link = LINK_MARK[useFleetStore((state) => state.link)];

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
      <div className="ml-auto text-[11px] leading-4">
        <SimClock />
      </div>
      <span className="text-[11px] leading-4 text-ink-2">
        <StatusMark tone={link.tone}>{link.text}</StatusMark>
      </span>
    </header>
  );
}
