// Unit tests for the capture table: the four sensor readings, the empty state, source and selection.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { makeObservation } from "@/lib/mission-factory";
import { formatSimTime } from "@/lib/sim-time";

import { CaptureTable } from "./capture-table";

const CAPTURES = [
  makeObservation({ id: 1, callsign: "PGS-03", sensor_type: "thermal", reading: { brightness_k: 351.2 }, confidence: 0.6 }),
  makeObservation({ id: 2, callsign: "ORN-01", sensor_type: "optical", reading: { smoke_visible: true, resolution_m: 30 } }),
  makeObservation({ id: 3, callsign: "TRS-02", sensor_type: "radar", reading: { burn_area_km2: 12.4 } }),
  makeObservation({
    id: 4,
    callsign: "OBL-04",
    sensor_type: "weather",
    reading: { cloud_cover_pct: 40, wind_kph: 22, wind_dir_deg: 270 },
  }),
];

function table(captures = CAPTURES, selectedId: number | null = null, onSelect = vi.fn()) {
  return render(<CaptureTable captures={captures} selectedId={selectedId} onSelect={onSelect} />);
}

describe("CaptureTable", () => {
  it("shows one line of text before the mission has executed", () => {
    table([]);

    expect(screen.getByText(/No captures yet/)).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("has the columns time, asset, target, reading, confidence and source", () => {
    table();

    expect(screen.getAllByRole("columnheader").map((h) => h.textContent)).toEqual([
      "Time (sim)",
      "Asset",
      "Target",
      "Reading",
      "Confidence",
      "Source",
    ]);
  });

  it("lists exactly the captures it is given, in the order given", () => {
    table();

    const rows = screen.getAllByRole("row").slice(1);
    expect(rows.map((row) => within(row).getAllByRole("cell")[1].textContent)).toEqual([
      "PGS-03",
      "ORN-01",
      "TRS-02",
      "OBL-04",
    ]);
  });

  it("shows each sensor reading with its unit", () => {
    table();

    expect(screen.getByText("351.2 K")).toBeInTheDocument();
    expect(screen.getByText("Smoke visible · 30.0 m")).toBeInTheDocument();
    expect(screen.getByText("12.4 km²")).toBeInTheDocument();
    expect(screen.getByText("40% cloud · 22.0 km/h · 270°")).toBeInTheDocument();
  });

  it("reads Simulated as the source of every capture", () => {
    table();

    expect(screen.getAllByText("Simulated")).toHaveLength(CAPTURES.length);
  });

  it("shows the capture time as sim time, the target as a hotspot and confidence as a percent", () => {
    table([makeObservation({ captured_at_min: 27712153, hotspot_id: 130509, confidence: 0.386 })]);

    expect(screen.getByText(formatSimTime(27712153).slice(4))).toBeInTheDocument();
    expect(screen.getByText("Hotspot 130509")).toBeInTheDocument();
    expect(screen.getByText("39%")).toBeInTheDocument();
  });

  it("right-aligns the confidence column", () => {
    table();

    expect(screen.getByRole("columnheader", { name: "Confidence" })).toHaveClass("text-right");
  });

  it("marks the selected capture", () => {
    table(CAPTURES, 3);

    const rows = screen.getAllByRole("row").slice(1);
    expect(rows[2]).toHaveAttribute("aria-current", "true");
    expect(rows[0]).not.toHaveAttribute("aria-current");
  });

  it("reports the ID of the capture that is chosen", async () => {
    const onSelect = vi.fn();
    table(CAPTURES, null, onSelect);

    await userEvent.click(screen.getByText("12.4 km²"));

    expect(onSelect).toHaveBeenCalledWith(3);
  });
});
