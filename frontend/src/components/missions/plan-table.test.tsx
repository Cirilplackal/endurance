// Component tests for PlanTable: the columns, the mono font and the values taken from the plan.
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { makeAssignment } from "@/lib/mission-factory";

import { PlanTable } from "./plan-table";

const asset = (id: number) => ({ 1: "ORN-01", 3: "PGS-03" })[id] ?? `SAT ${id}`;
const target = (id: number) => (id === 130102 ? "40.12°N 122.05°W" : undefined);

describe("PlanTable", () => {
  it("has the columns asset, target, pass start and reason", () => {
    render(<PlanTable assignments={[makeAssignment()]} asset={asset} target={target} />);

    const headers = screen.getAllByRole("columnheader").map((h) => h.textContent);
    expect(headers).toEqual(["#", "Asset", "Target", "Pass start", "Reason"]);
  });

  it("shows one row per assignment, matching the plan", () => {
    const assignments = [
      makeAssignment(),
      makeAssignment({ satellite_id: 1, hotspot_id: 130103, start_min: 27705200, reason: "Second look." }),
    ];
    render(<PlanTable assignments={assignments} asset={asset} target={target} />);

    const rows = screen.getAllByRole("row").slice(1);
    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getByText("PGS-03")).toBeInTheDocument();
    expect(within(rows[0]).getByText("Hotspot 130102")).toBeInTheDocument();
    expect(within(rows[0]).getByText("40.12°N 122.05°W")).toBeInTheDocument();
    expect(within(rows[1]).getByText("ORN-01")).toBeInTheDocument();
    expect(within(rows[1]).getByText("Second look.")).toBeInTheDocument();
  });

  it("shows the pass start as sim time", () => {
    render(<PlanTable assignments={[makeAssignment({ start_min: 0 })]} asset={asset} target={target} />);

    expect(screen.getByText("SIM 2026-01-01 00:00:00Z")).toBeInTheDocument();
  });

  it("sets the callsign, target, time and index in the mono font", () => {
    render(<PlanTable assignments={[makeAssignment({ start_min: 0 })]} asset={asset} target={target} />);

    for (const mono of [
      screen.getByText("PGS-03"),
      screen.getByText("Hotspot 130102"),
      screen.getByText("SIM 2026-01-01 00:00:00Z"),
      screen.getByText("1"),
    ]) {
      expect((mono.closest("td") as HTMLElement).className).toContain("font-mono");
    }
  });

  it("leaves the reason in the body font", () => {
    render(<PlanTable assignments={[makeAssignment()]} asset={asset} target={target} />);

    const reason = screen.getByText(/strongest fire front/);
    expect(reason.className).not.toContain("font-mono");
  });

  it("says so when the plan has no assignments", () => {
    render(<PlanTable assignments={[]} asset={asset} target={target} />);

    expect(screen.getByText("The plan has no assignments.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("falls back to the satellite number when the fleet is not loaded", () => {
    render(<PlanTable assignments={[makeAssignment({ satellite_id: 9 })]} asset={asset} target={target} />);

    expect(screen.getByText("SAT 9")).toBeInTheDocument();
  });
});
