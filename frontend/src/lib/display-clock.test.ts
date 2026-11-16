// Unit tests for the display sim clock.
import { describe, expect, it } from "vitest";

import { displaySimTimeMin } from "./display-clock";

describe("displaySimTimeMin", () => {
  it("starts at the anchor", () => {
    expect(displaySimTimeMin(120, 0)).toBe(120);
  });

  it("advances 5 simulated minutes per real second", () => {
    expect(displaySimTimeMin(120, 2000)).toBe(130);
    expect(displaySimTimeMin(0, 500)).toBe(2.5);
  });
});
