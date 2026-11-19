// Unit tests for the capture inspector: full detail, per-sensor readings, Simulated tag and clearing.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { makeObservation } from "@/lib/mission-factory";
import { formatSimTime } from "@/lib/sim-time";

import { CaptureInspector, NoCaptureSelected } from "./capture-inspector";

describe("CaptureInspector", () => {
  it("shows a Simulated tag", () => {
    render(<CaptureInspector capture={makeObservation()} onClear={vi.fn()} />);

    expect(screen.getAllByText("Simulated").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("region", { name: "Capture" })).toHaveTextContent("Simulated");
  });

  it("shows the capture, its asset and target, time, position, confidence and size", () => {
    render(
      <CaptureInspector
        capture={makeObservation({
          id: 9,
          mission_id: 22,
          callsign: "PGS-03",
          hotspot_id: 130509,
          hotspot_lat: -36.5,
          hotspot_lon: 147.25,
          footprint_lat: -36.1,
          footprint_lon: 146.9,
          captured_at_min: 27712153,
          confidence: 0.386,
          data_size_mb: 40,
        })}
        onClear={vi.fn()}
      />,
    );

    expect(screen.getByText("Capture 9 · PGS-03")).toBeInTheDocument();
    expect(screen.getByText("Hotspot 130509")).toBeInTheDocument();
    expect(screen.getByText("36.50°S 147.25°E")).toBeInTheDocument();
    expect(screen.getByText("36.10°S 146.90°E")).toBeInTheDocument();
    expect(screen.getByText(formatSimTime(27712153))).toBeInTheDocument();
    expect(screen.getByText("39%")).toBeInTheDocument();
    expect(screen.getByText("40.0 MB")).toBeInTheDocument();
  });

  it.each([
    ["thermal", { brightness_k: 351.2 }, ["Brightness", "351.2 K"]],
    ["optical", { smoke_visible: false, resolution_m: 10 }, ["Smoke", "Not visible", "10.0 m"]],
    ["radar", { burn_area_km2: 12.4 }, ["Burn area", "12.4 km²"]],
    [
      "weather",
      { cloud_cover_pct: 40, wind_kph: 22, wind_dir_deg: 270 },
      ["Cloud cover", "40%", "22.0 km/h", "270°"],
    ],
  ] as const)("shows the %s reading with units", (sensor, reading, texts) => {
    render(
      <CaptureInspector capture={makeObservation({ sensor_type: sensor, reading })} onClear={vi.fn()} />,
    );

    for (const text of texts) expect(screen.getByText(text)).toBeInTheDocument();
  });

  it("gives the source as Simulated", () => {
    render(<CaptureInspector capture={makeObservation()} onClear={vi.fn()} />);

    expect(screen.getByText("Source").nextSibling).toHaveTextContent("Simulated");
  });

  it("clears the selection from its control", async () => {
    const onClear = vi.fn();
    render(<CaptureInspector capture={makeObservation()} onClear={onClear} />);

    await userEvent.click(screen.getByRole("button", { name: "Clear selection" }));

    expect(onClear).toHaveBeenCalledOnce();
  });
});

describe("NoCaptureSelected", () => {
  it("says what to do in one line", () => {
    render(<NoCaptureSelected />);

    expect(screen.getByText("Select a capture to see its detail.")).toBeInTheDocument();
  });
});
