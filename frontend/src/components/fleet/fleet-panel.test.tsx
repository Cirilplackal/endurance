// Unit tests for FleetPanel: loading, loaded, selected and error states.
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { makeFleet } from "@/lib/fleet-factory";
import { useFleetStore } from "@/stores/fleet";

import { FleetPanel } from "./fleet-panel";

const refresh = vi.fn();

beforeEach(() => {
  refresh.mockReset();
  useFleetStore.setState({
    fleet: null,
    error: null,
    selectedSatelliteId: null,
    link: "checking",
    refresh,
  });
});

describe("FleetPanel", () => {
  it("shows a loading line before the first response", () => {
    render(<FleetPanel />);

    expect(screen.getByText(/Loading the fleet/)).toBeInTheDocument();
  });

  it("lists the four satellites with a Simulated tag when loaded", () => {
    useFleetStore.setState({ fleet: makeFleet() });

    render(<FleetPanel />);

    expect(screen.getAllByRole("button", { name: /-0\d/ })).toHaveLength(4);
    expect(screen.getByText("Simulated")).toBeInTheDocument();
  });

  it("opens the inspector for the selected satellite and goes back to the list", () => {
    useFleetStore.setState({ fleet: makeFleet() });
    render(<FleetPanel />);

    fireEvent.click(screen.getByRole("button", { name: /OBLIVION/ }));

    expect(screen.getByText("101 min")).toBeInTheDocument();
    expect(screen.getByText("Simulated")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Back to fleet" }));

    expect(screen.getAllByRole("button", { name: /-0\d/ })).toHaveLength(4);
  });

  it("shows one error line and a retry control when the backend is down", () => {
    useFleetStore.setState({
      error: "Could not load the fleet. Check that the backend is running, then retry.",
    });
    render(<FleetPanel />);

    expect(screen.getByRole("alert")).toHaveTextContent("Could not load the fleet");

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    expect(refresh).toHaveBeenCalledOnce();
  });
});
