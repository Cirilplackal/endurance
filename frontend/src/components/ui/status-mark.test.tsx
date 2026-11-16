// Unit tests for StatusMark: text plus a square in the requested tone.
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { StatusMark } from "./status-mark";

describe("StatusMark", () => {
  it("shows its text", () => {
    render(<StatusMark tone="ok">Link nominal</StatusMark>);

    expect(screen.getByText("Link nominal")).toBeInTheDocument();
  });

  it.each([
    ["ok", "bg-signal-ok"],
    ["warn", "bg-signal-warn"],
    ["alert", "bg-signal-alert"],
  ] as const)("draws a %s mark in %s", (tone, className) => {
    const { container } = render(<StatusMark tone={tone}>x</StatusMark>);

    expect(container.querySelector(`[data-tone="${tone}"]`)).toHaveClass(className);
  });
});
