// Unit tests for the Replay control over the globe.
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { makeMission, makeObservation } from "@/lib/mission-factory";
import { useMissionStore } from "@/stores/missions";
import { useSimClockStore } from "@/stores/sim-clock";

import { ReplayControl } from "./replay-control";

beforeEach(() => {
  useMissionStore.setState({
    missions: [makeMission({ id: 8, status: "completed" })],
    openId: 8,
    observations: {},
    replayId: null,
  });
  useSimClockStore.setState({
    live: true,
    playing: true,
    speed: 60,
    localBase: null,
    liveAnchor: { simMin: 5, atMs: performance.now(), minPerS: 1 },
  });
});

describe("ReplayControl", () => {
  it("is hidden while the open mission has no captures", () => {
    render(<ReplayControl />);

    expect(screen.queryByRole("button", { name: "Replay captures" })).not.toBeInTheDocument();
  });

  it("is hidden when no mission is open", () => {
    useMissionStore.setState({ openId: null, observations: { 8: [makeObservation({ id: 1 })] } });

    render(<ReplayControl />);

    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("is shown once the mission has captures", () => {
    useMissionStore.setState({ observations: { 8: [makeObservation({ id: 1 })] } });

    render(<ReplayControl />);

    expect(screen.getByRole("button", { name: "Replay captures" })).toHaveTextContent("Replay");
  });

  it("starts the replay on the display clock when pressed", async () => {
    useMissionStore.setState({
      observations: { 8: [makeObservation({ id: 1, captured_at_min: 1000 })] },
    });
    render(<ReplayControl />);

    await userEvent.click(screen.getByRole("button", { name: "Replay captures" }));

    expect(useMissionStore.getState().replayId).toBe(8);
    expect(useSimClockStore.getState().live).toBe(false);
    expect(useSimClockStore.getState().currentSimTimeMin()).toBeLessThan(1000);
  });
});
