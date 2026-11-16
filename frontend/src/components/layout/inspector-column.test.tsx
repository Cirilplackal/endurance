// Unit tests for the inspector column: fleet by default, the hotspot when one is selected.
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";

import { makeFleet } from "@/lib/fleet-factory";
import { makeHotspot } from "@/lib/hotspot-factory";
import { useFleetStore } from "@/stores/fleet";
import { useHotspotStore } from "@/stores/hotspots";

import { InspectorColumn } from "./inspector-column";

beforeEach(() => {
  useFleetStore.setState({ fleet: makeFleet(), error: null, selectedSatelliteId: null });
  useHotspotStore.setState({ hotspots: [makeHotspot({ id: 1 })], selectedHotspotId: null });
});

describe("InspectorColumn", () => {
  it("shows the fleet when nothing is selected", () => {
    render(<InspectorColumn />);

    expect(screen.getByText("ORION")).toBeInTheDocument();
    expect(screen.queryByText("Hotspot 1")).not.toBeInTheDocument();
  });

  it("shows the hotspot when one is selected", () => {
    useHotspotStore.setState({ selectedHotspotId: 1 });

    render(<InspectorColumn />);

    expect(screen.getByText("Hotspot 1")).toBeInTheDocument();
    expect(screen.queryByText("ORION")).not.toBeInTheDocument();
  });

  it("shows the satellite inspector when a satellite is selected", () => {
    useFleetStore.setState({ selectedSatelliteId: 2 });

    render(<InspectorColumn />);

    expect(screen.getByText("Back to fleet")).toBeInTheDocument();
    expect(screen.getByText("TARS")).toBeInTheDocument();
    expect(screen.queryByText("Hotspot 1")).not.toBeInTheDocument();
  });
});
