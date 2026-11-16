// Unit tests for the hotspot inspector: the facts, the source tag and the back control.
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { makeHotspot, makeSyntheticHotspot } from "@/lib/hotspot-factory";
import { useHotspotStore } from "@/stores/hotspots";

import { HotspotInspector, SelectedHotspotInspector } from "./hotspot-inspector";

describe("HotspotInspector", () => {
  it("shows latitude and longitude, brightness, confidence and detection time", () => {
    render(<HotspotInspector hotspot={makeHotspot()} onBack={vi.fn()} />);

    expect(screen.getByText("40.12°N 122.05°W")).toBeInTheDocument();
    expect(screen.getByText("351.2 K")).toBeInTheDocument();
    expect(screen.getByText("80%")).toBeInTheDocument();
    expect(screen.getByText("2026-11-15 10:00Z")).toBeInTheDocument();
  });

  it("shows the values in the mono font", () => {
    render(<HotspotInspector hotspot={makeHotspot()} onBack={vi.fn()} />);

    expect(screen.getByText("351.2 K")).toHaveClass("font-mono");
  });

  it("tags a FIRMS hotspot NASA FIRMS and not Simulated", () => {
    render(<HotspotInspector hotspot={makeHotspot()} onBack={vi.fn()} />);

    expect(screen.getAllByText("NASA FIRMS").length).toBeGreaterThan(0);
    expect(screen.queryByText("Simulated")).not.toBeInTheDocument();
  });

  it("tags a synthetic hotspot Simulated", () => {
    render(<HotspotInspector hotspot={makeSyntheticHotspot()} onBack={vi.fn()} />);

    expect(screen.getAllByText("Simulated").length).toBeGreaterThan(0);
    expect(screen.queryByText("NASA FIRMS")).not.toBeInTheDocument();
  });

  it("calls onBack from the back control", () => {
    const onBack = vi.fn();
    render(<HotspotInspector hotspot={makeHotspot()} onBack={onBack} />);

    fireEvent.click(screen.getByRole("button", { name: "Back to fleet" }));

    expect(onBack).toHaveBeenCalledOnce();
  });
});

describe("SelectedHotspotInspector", () => {
  beforeEach(() => {
    useHotspotStore.setState({
      hotspots: [makeHotspot({ id: 1 }), makeSyntheticHotspot({ id: 2 })],
      selectedHotspotId: null,
    });
  });

  it("renders nothing when no hotspot is selected", () => {
    const { container } = render(<SelectedHotspotInspector />);

    expect(container).toBeEmptyDOMElement();
  });

  it("shows the selected hotspot and clears the selection on back", () => {
    useHotspotStore.setState({ selectedHotspotId: 2 });
    render(<SelectedHotspotInspector />);

    expect(screen.getByText("Hotspot 2")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Back to fleet" }));

    expect(useHotspotStore.getState().selectedHotspotId).toBeNull();
  });
});
