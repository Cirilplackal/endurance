// Unit tests for FleetList: rows, values and selection.
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { makeFleet, makeSatellite } from "@/lib/fleet-factory";

import { FleetList } from "./fleet-list";

describe("FleetList", () => {
  it("shows one row per satellite with callsign and name", () => {
    render(<FleetList satellites={makeFleet().satellites} selectedId={null} onSelect={vi.fn()} />);

    for (const text of ["ORN-01", "ORION", "TRS-02", "TARS", "PGS-03", "PEGASUS", "OBL-04", "OBLIVION"]) {
      expect(screen.getByText(text)).toBeInTheDocument();
    }
  });

  it("shows status, battery and storage values in the mono font", () => {
    const sat = makeSatellite({ status: "tasked", battery_pct: 57.4, storage_pct: 15 });

    render(<FleetList satellites={[sat]} selectedId={null} onSelect={vi.fn()} />);

    expect(screen.getByText("Tasked")).toBeInTheDocument();
    expect(screen.getByText("57%")).toHaveClass("font-mono");
    expect(screen.getByText("15%")).toHaveClass("font-mono");
  });

  it("calls onSelect with the id of the clicked row", () => {
    const onSelect = vi.fn();
    render(<FleetList satellites={makeFleet().satellites} selectedId={null} onSelect={onSelect} />);

    fireEvent.click(screen.getByRole("button", { name: /TARS/ }));

    expect(onSelect).toHaveBeenCalledWith(2);
  });

  it("marks the selected row as pressed", () => {
    render(<FleetList satellites={makeFleet().satellites} selectedId={3} onSelect={vi.fn()} />);

    expect(screen.getByRole("button", { name: /PEGASUS/ })).toHaveAttribute("aria-pressed", "true");
  });
});
