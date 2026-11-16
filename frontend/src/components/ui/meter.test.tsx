// Unit tests for Meter: width and the battery colour thresholds.
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { batteryFillClass, Meter } from "./meter";

describe("batteryFillClass", () => {
  it.each([
    [100, "bg-ink-1"],
    [31, "bg-ink-1"],
    [30, "bg-signal-warn"],
    [10, "bg-signal-warn"],
    [9.9, "bg-signal-alert"],
    [0, "bg-signal-alert"],
  ])("maps %s%% to %s", (pct, expected) => {
    expect(batteryFillClass(pct)).toBe(expected);
  });
});

describe("Meter", () => {
  it("fills to the given percentage", () => {
    render(<Meter value={42} label="Storage" />);

    expect(screen.getByRole("meter", { name: "Storage" })).toHaveAttribute("aria-valuenow", "42");
    expect(screen.getByTestId("meter-fill")).toHaveStyle({ width: "42%" });
  });

  it("stays white at a low level when it is not a battery", () => {
    render(<Meter value={5} label="Storage" />);

    expect(screen.getByTestId("meter-fill")).toHaveClass("bg-ink-1");
  });

  it("turns red below 10% when it is a battery", () => {
    render(<Meter value={5} label="Battery" battery />);

    expect(screen.getByTestId("meter-fill")).toHaveClass("bg-signal-alert");
  });

  it("clamps values outside 0-100", () => {
    render(<Meter value={140} label="Battery" battery />);

    expect(screen.getByRole("meter")).toHaveAttribute("aria-valuenow", "100");
  });
});
