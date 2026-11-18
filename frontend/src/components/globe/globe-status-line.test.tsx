// Unit tests for the count line on the globe.
import { act, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";

import { makeFleet } from "@/lib/fleet-factory";
import { makeHotspot } from "@/lib/hotspot-factory";
import { useFleetStore } from "@/stores/fleet";
import { makeObservation } from "@/lib/mission-factory";
import { useHotspotStore } from "@/stores/hotspots";
import { useMissionStore } from "@/stores/missions";
import { useSimClockStore } from "@/stores/sim-clock";

import { countLine, GlobeStatusLine } from "./globe-status-line";

describe("countLine", () => {
  it("reads assets, hotspots and observed hotspots", () => {
    expect(countLine(4, 56, 3)).toBe("4 assets · 56 hotspots · 3 observed");
  });

  it("shows a dash for each count that is unknown", () => {
    expect(countLine(null, null, null)).toBe("– assets · – hotspots · – observed");
    expect(countLine(4, null, null)).toBe("4 assets · – hotspots · – observed");
  });
});

describe("GlobeStatusLine", () => {
  beforeEach(() => {
    useFleetStore.setState({ fleet: null });
    useHotspotStore.setState({ hotspots: null });
  });

  it("shows dashes while nothing is loaded, as when the backend is stopped", () => {
    render(<GlobeStatusLine />);

    expect(screen.getByText("– assets · – hotspots · – observed")).toBeInTheDocument();
  });

  it("shows the satellite and hotspot counts once loaded", () => {
    useFleetStore.setState({ fleet: makeFleet() });
    useHotspotStore.setState({ hotspots: [makeHotspot({ id: 1 }), makeHotspot({ id: 2 })] });

    render(<GlobeStatusLine />);

    expect(screen.getByText("4 assets · 2 hotspots · 0 observed")).toBeInTheDocument();
  });

  it("shows zero when the backend answered with no hotspots", () => {
    useFleetStore.setState({ fleet: makeFleet() });
    useHotspotStore.setState({ hotspots: [] });

    render(<GlobeStatusLine />);

    expect(screen.getByText("4 assets · 0 hotspots · 0 observed")).toBeInTheDocument();
  });

  it("uses the mono font", () => {
    render(<GlobeStatusLine />);

    expect(screen.getByText(/assets/)).toHaveClass("font-mono");
  });
});

describe("GlobeStatusLine observed count", () => {
  beforeEach(() => {
    useFleetStore.setState({ fleet: makeFleet() });
    useMissionStore.setState({ openId: null, observations: {}, replayId: null });
    // A replay runs on the local clock; going live would end it.
    useSimClockStore.setState({ simTimeMin: null, live: false });
  });

  it("counts the hotspots the server reports as observed", () => {
    useHotspotStore.setState({
      hotspots: [makeHotspot({ id: 1, observed_at_min: 100 }), makeHotspot({ id: 2 })],
    });

    render(<GlobeStatusLine />);

    expect(screen.getByText("4 assets · 2 hotspots · 1 observed")).toBeInTheDocument();
  });

  it("adds the captures of the open mission, once per hotspot", () => {
    useHotspotStore.setState({ hotspots: [makeHotspot({ id: 1 }), makeHotspot({ id: 2 })] });
    useMissionStore.setState({
      openId: 8,
      observations: {
        8: [
          makeObservation({ id: 1, hotspot_id: 1, captured_at_min: 100 }),
          makeObservation({ id: 2, hotspot_id: 1, captured_at_min: 200 }),
        ],
      },
    });

    render(<GlobeStatusLine />);

    expect(screen.getByText("4 assets · 2 hotspots · 1 observed")).toBeInTheDocument();
  });

  it("follows the display clock during a replay", () => {
    useHotspotStore.setState({ hotspots: [makeHotspot({ id: 1 }), makeHotspot({ id: 2 })] });
    useMissionStore.setState({
      openId: 8,
      replayId: 8,
      observations: {
        8: [
          makeObservation({ id: 1, hotspot_id: 1, captured_at_min: 100 }),
          makeObservation({ id: 2, hotspot_id: 2, captured_at_min: 200 }),
        ],
      },
    });
    useSimClockStore.setState({ simTimeMin: 99 });
    render(<GlobeStatusLine />);
    expect(screen.getByText(/· 0 observed/)).toBeInTheDocument();

    act(() => useSimClockStore.setState({ simTimeMin: 150 }));
    expect(screen.getByText(/· 1 observed/)).toBeInTheDocument();

    act(() => useSimClockStore.setState({ simTimeMin: 250 }));
    expect(screen.getByText(/· 2 observed/)).toBeInTheDocument();
  });
});
