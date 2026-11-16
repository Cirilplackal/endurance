// Unit tests for sim time formatting.
import { describe, expect, it } from "vitest";

import { formatSimTime } from "./sim-time";

describe("formatSimTime", () => {
  it("formats sim minute 0 as the epoch", () => {
    expect(formatSimTime(0)).toBe("SIM 2026-01-01 00:00:00Z");
  });

  it("adds minutes and seconds", () => {
    expect(formatSimTime(61.5)).toBe("SIM 2026-01-01 01:01:30Z");
  });

  it("rolls over to the next day and month", () => {
    expect(formatSimTime(31 * 24 * 60 + 90)).toBe("SIM 2026-02-01 01:30:00Z");
  });
});
