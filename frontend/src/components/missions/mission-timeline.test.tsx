// Unit tests for the mission timeline: one line per event, mono timestamps, and the empty state.
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { makeObservation } from "@/lib/mission-factory";
import type { MissionEvent } from "@/types/mission";

import { MissionTimeline } from "./mission-timeline";

const EVENTS: MissionEvent[] = [
  { type: "status_changed", at: "2026-11-17T17:36:15.686Z", data: { status: "planning" } },
  {
    type: "agent_step",
    at: "2026-11-17T17:36:27.756Z",
    data: { agent: "commander", step: "commander_parse", summary: "Sensors needed: thermal.", duration_ms: 12061 },
  },
  { type: "capture", at: "2026-11-17T17:36:37.906Z", data: { observation: makeObservation({ id: 5 }) } },
];

describe("MissionTimeline", () => {
  it("says so in one line before any event", () => {
    render(<MissionTimeline events={[]} />);

    expect(screen.getByText("No events yet.")).toBeInTheDocument();
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
  });

  it("shows one line per event, in the order given", () => {
    render(<MissionTimeline events={EVENTS} />);

    const lines = within(screen.getByRole("list")).getAllByRole("listitem");
    expect(lines).toHaveLength(3);
    expect(lines[0]).toHaveTextContent("Status Planning");
    expect(lines[1]).toHaveTextContent("commander: Sensors needed: thermal. (12.1 s)");
    expect(lines[2]).toHaveTextContent("Captured hotspot 130102: PGS-03, thermal");
  });

  it("puts a mono UTC timestamp before each line", () => {
    render(<MissionTimeline events={EVENTS} />);

    const time = screen.getByText("17:36:15Z");
    expect(time).toHaveClass("font-mono");
    expect(time).toHaveAttribute("datetime", "2026-11-17T17:36:15.686Z");
  });
});
