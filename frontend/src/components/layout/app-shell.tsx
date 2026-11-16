// App shell: 40 px top bar, 44 px icon rail, and the page content on the canvas.
import { Suspense, type ReactNode } from "react";

import { FleetPoller } from "@/components/fleet/fleet-poller";

import { IconRail } from "./icon-rail";
import { TopBar } from "./top-bar";

/** Frames every page with the top bar and the icon rail. */
export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="grid h-full grid-cols-[44px_1fr] grid-rows-[40px_1fr]">
      {/* Both bars read the pathname, which suspends on routes with unknown dynamic params. */}
      <Suspense fallback={<div className="col-span-2 border-b border-line bg-panel" />}>
        <TopBar />
      </Suspense>
      <Suspense fallback={<div className="border-r border-line bg-panel" />}>
        <IconRail />
      </Suspense>
      <FleetPoller />
      <main className="min-w-0 overflow-auto bg-canvas">{children}</main>
    </div>
  );
}
