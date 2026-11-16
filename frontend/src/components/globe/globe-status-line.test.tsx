// Unit tests for the count line on the globe.
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";

import { makeFleet } from "@/lib/fleet-factory";
import { makeHotspot } from "@/lib/hotspot-factory";
import { useFleetStore } from "@/stores/fleet";
import { useHotspotStore } from "@/stores/hotspots";

import { countLine, GlobeStatusLine } from "./globe-status-line";

describe("countLine", () => {
  it("reads assets and hotspots", () => {
    expect(countLine(4, 56)).toBe("4 assets · 56 hotspots");
  });

  it("shows a dash for each count that is unknown", () => {
    expect(countLine(null, null)).toBe("– assets · – hotspots");
    expect(countLine(4, null)).toBe("4 assets · – hotspots");
  });
});

describe("GlobeStatusLine", () => {
  beforeEach(() => {
    useFleetStore.setState({ fleet: null });
    useHotspotStore.setState({ hotspots: null });
  });

  it("shows dashes while nothing is loaded, as when the backend is stopped", () => {
    render(<GlobeStatusLine />);

    expect(screen.getByText("– assets · – hotspots")).toBeInTheDocument();
  });

  it("shows the satellite and hotspot counts once loaded", () => {
    useFleetStore.setState({ fleet: makeFleet() });
    useHotspotStore.setState({ hotspots: [makeHotspot({ id: 1 }), makeHotspot({ id: 2 })] });

    render(<GlobeStatusLine />);

    expect(screen.getByText("4 assets · 2 hotspots")).toBeInTheDocument();
  });

  it("shows zero when the backend answered with no hotspots", () => {
    useFleetStore.setState({ fleet: makeFleet() });
    useHotspotStore.setState({ hotspots: [] });

    render(<GlobeStatusLine />);

    expect(screen.getByText("4 assets · 0 hotspots")).toBeInTheDocument();
  });

  it("uses the mono font", () => {
    render(<GlobeStatusLine />);

    expect(screen.getByText(/assets/)).toHaveClass("font-mono");
  });
});
