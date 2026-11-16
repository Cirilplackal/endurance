// Unit tests for the app shell: wordmark, breadcrumb, rail and page content.
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useFleetStore } from "@/stores/fleet";

import { AppShell } from "./app-shell";

const pathname = vi.hoisted(() => ({ current: "/" }));

// The shell polls the fleet; keep these tests off the network.
vi.mock("@/lib/api", () => ({
  getFleet: () => new Promise(() => {}),
  getHealth: () => new Promise(() => {}),
  getSimClock: () => new Promise(() => {}),
  getHotspots: () => new Promise(() => {}),
}));

vi.mock("next/navigation", () => ({
  usePathname: () => pathname.current,
}));

describe("AppShell", () => {
  beforeEach(() => {
    pathname.current = "/";
  });

  it("shows the wordmark in the top bar", () => {
    render(<AppShell>content</AppShell>);

    expect(screen.getByRole("banner")).toHaveTextContent("ENDURANCE");
  });

  it("names the current module in the breadcrumb", () => {
    render(<AppShell>content</AppShell>);

    expect(screen.getByRole("navigation", { name: "Breadcrumb" })).toHaveTextContent("Overview");
  });

  it("marks the current module as active in the rail", () => {
    render(<AppShell>content</AppShell>);

    expect(screen.getByRole("link", { name: "Overview" })).toHaveAttribute("aria-current", "page");
  });

  it("marks no module as active on an unknown route", () => {
    pathname.current = "/nowhere";

    render(<AppShell>content</AppShell>);

    expect(screen.getByRole("link", { name: "Overview" })).not.toHaveAttribute("aria-current");
    expect(screen.queryByRole("navigation", { name: "Breadcrumb" })).toBeNull();
  });

  it("renders the page inside the main region", () => {
    render(<AppShell>page body</AppShell>);

    expect(screen.getByRole("main")).toHaveTextContent("page body");
  });

  it.each([
    ["nominal", "Link nominal"],
    ["down", "Link down"],
  ] as const)("shows the %s link status in the top bar", (link, text) => {
    useFleetStore.setState({ link });

    render(<AppShell>content</AppShell>);

    expect(screen.getByRole("banner")).toHaveTextContent(text);
  });
});
