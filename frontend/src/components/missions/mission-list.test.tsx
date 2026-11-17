// Component tests for MissionList: loading, empty, rows with status and time, and opening a mission.
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { makeMission } from "@/lib/mission-factory";

import { MissionList } from "./mission-list";

describe("MissionList", () => {
  it("shows a loading line before the first response", () => {
    render(<MissionList missions={null} openId={null} error={null} onOpen={vi.fn()} />);

    expect(screen.getByText(/Loading the missions/)).toBeInTheDocument();
  });

  it("says there are no missions yet", () => {
    render(<MissionList missions={[]} openId={null} error={null} onOpen={vi.fn()} />);

    expect(screen.getByText(/No missions yet/)).toBeInTheDocument();
  });

  it("shows each mission with its status and its creation time in the mono font", () => {
    const missions = [
      makeMission({ id: 2, status: "planning", objective: "Second." }),
      makeMission({ id: 1, status: "completed", objective: "First." }),
    ];
    render(<MissionList missions={missions} openId={null} error={null} onOpen={vi.fn()} />);

    expect(screen.getAllByRole("button")).toHaveLength(2);
    expect(screen.getByText("Planning")).toBeInTheDocument();
    expect(screen.getByText("Completed")).toBeInTheDocument();
    expect(screen.getByText("#2 · 2026-11-17 15:37Z")).toHaveClass("font-mono");
  });

  it("opens the mission that is clicked and marks the open one", () => {
    const onOpen = vi.fn();
    const missions = [makeMission({ id: 2, objective: "Second." }), makeMission({ id: 1, objective: "First." })];
    render(<MissionList missions={missions} openId={1} error={null} onOpen={onOpen} />);

    fireEvent.click(screen.getByRole("button", { name: /Second\./ }));

    expect(onOpen).toHaveBeenCalledWith(2);
    expect(screen.getByRole("button", { name: /First\./ })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: /Second\./ })).toHaveAttribute("aria-pressed", "false");
  });

  it("shows one error line and keeps the list it has", () => {
    render(
      <MissionList
        missions={[makeMission()]}
        openId={null}
        error="Could not refresh the mission. Check that the backend is running, then retry."
        onOpen={vi.fn()}
      />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent("Could not refresh the mission");
    expect(screen.getAllByRole("button")).toHaveLength(1);
  });
});
