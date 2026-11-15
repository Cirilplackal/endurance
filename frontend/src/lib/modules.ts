// The dashboard modules shown in the icon rail and the breadcrumb.
import { LayoutDashboard, type LucideIcon } from "lucide-react";

/** One dashboard module: a route with a rail icon. */
export interface AppModule {
  href: string;
  label: string;
  icon: LucideIcon;
}

/** Modules in rail order. Later sprints add fleet, missions and captures. */
export const MODULES: readonly AppModule[] = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
];

/** Returns the module that owns a pathname, or undefined for an unknown route. */
export function findModule(pathname: string): AppModule | undefined {
  return MODULES.find((module) =>
    module.href === "/" ? pathname === "/" : pathname.startsWith(module.href),
  );
}
