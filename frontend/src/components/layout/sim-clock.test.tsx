// Unit tests for the SimClock top-bar control: display, buttons and the space bar.
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useSimClockStore } from "@/stores/sim-clock";

import { SimClock } from "./sim-clock";

const actions = {
  togglePlay: vi.fn(),
  setSpeed: vi.fn(),
  goLive: vi.fn(),
  start: vi.fn(),
  tick: vi.fn(),
};

beforeEach(() => {
  Object.values(actions).forEach((fn) => fn.mockReset());
  useSimClockStore.setState({
    simTimeMin: 61.5,
    speed: 60,
    playing: true,
    live: true,
    ...actions,
  });
});

describe("SimClock", () => {
  it("shows the sim time in the mono font", () => {
    render(<SimClock />);

    const time = screen.getByLabelText("Sim time");
    expect(time).toHaveTextContent("SIM 2026-01-01 01:01:30Z");
    expect(time).toHaveClass("font-mono");
  });

  it("shows a placeholder before the backend has answered", () => {
    useSimClockStore.setState({ simTimeMin: null });

    render(<SimClock />);

    expect(screen.getByLabelText("Sim time")).toHaveTextContent("SIM --");
  });

  it("marks Live as pressed in live mode and no speed", () => {
    render(<SimClock />);

    expect(screen.getByRole("button", { name: "Live" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "300×" })).toHaveAttribute("aria-pressed", "false");
  });

  it("marks the chosen speed as pressed outside live mode", () => {
    useSimClockStore.setState({ live: false, speed: 300 });

    render(<SimClock />);

    expect(screen.getByRole("button", { name: "300×" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Live" })).toHaveAttribute("aria-pressed", "false");
  });

  it("offers the four speeds and sets the one clicked", () => {
    render(<SimClock />);

    for (const label of ["1×", "60×", "300×", "1200×"]) {
      expect(screen.getByRole("button", { name: label })).toBeInTheDocument();
    }
    fireEvent.click(screen.getByRole("button", { name: "1200×" }));

    expect(actions.setSpeed).toHaveBeenCalledWith(1200);
  });

  it("returns to live when Live is clicked", () => {
    useSimClockStore.setState({ live: false });
    render(<SimClock />);

    fireEvent.click(screen.getByRole("button", { name: "Live" }));

    expect(actions.goLive).toHaveBeenCalledOnce();
  });

  it("labels the play control by what it will do", () => {
    useSimClockStore.setState({ live: false, playing: false });

    render(<SimClock />);

    expect(screen.getByRole("button", { name: "Play" })).toBeInTheDocument();
  });

  it("toggles play and pause on the space bar", () => {
    render(<SimClock />);

    fireEvent.keyDown(document.body, { code: "Space" });

    expect(actions.togglePlay).toHaveBeenCalledOnce();
  });

  it("ignores the space bar while an input has focus", () => {
    render(
      <>
        <SimClock />
        <input aria-label="Note" />
      </>,
    );

    fireEvent.keyDown(screen.getByLabelText("Note"), { code: "Space" });

    expect(actions.togglePlay).not.toHaveBeenCalled();
  });

  it("ignores the space bar while a button has focus", () => {
    render(<SimClock />);

    fireEvent.keyDown(screen.getByRole("button", { name: "60×" }), { code: "Space" });

    expect(actions.togglePlay).not.toHaveBeenCalled();
  });
});
