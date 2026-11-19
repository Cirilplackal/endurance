// Unit tests for how readings and other capture values are written, per sensor and with units.
import { describe, expect, it } from "vitest";

import { formatConfidence, formatDataSize, formatReading, readingFacts } from "./captures";

describe("thermal readings", () => {
  it("give the brightness in kelvin", () => {
    expect(readingFacts("thermal", { brightness_k: 351.24 })).toEqual([
      { label: "Brightness", value: "351.2 K" },
    ]);
    expect(formatReading("thermal", { brightness_k: 351.24 })).toBe("351.2 K");
  });
});

describe("optical readings", () => {
  it("give smoke and resolution in metres", () => {
    expect(readingFacts("optical", { smoke_visible: true, resolution_m: 30 })).toEqual([
      { label: "Smoke", value: "Visible" },
      { label: "Resolution", value: "30.0 m" },
    ]);
    expect(formatReading("optical", { smoke_visible: true, resolution_m: 30 })).toBe(
      "Smoke visible · 30.0 m",
    );
  });

  it("say when no smoke was seen", () => {
    expect(formatReading("optical", { smoke_visible: false, resolution_m: 10 })).toBe(
      "No smoke · 10.0 m",
    );
    expect(readingFacts("optical", { smoke_visible: false, resolution_m: 10 })[0].value).toBe(
      "Not visible",
    );
  });
});

describe("radar readings", () => {
  it("give the burn area in square kilometres", () => {
    expect(readingFacts("radar", { burn_area_km2: 12.36 })).toEqual([
      { label: "Burn area", value: "12.4 km²" },
    ]);
    expect(formatReading("radar", { burn_area_km2: 12.36 })).toBe("12.4 km²");
  });
});

describe("weather readings", () => {
  const reading = { cloud_cover_pct: 40.4, wind_kph: 22.04, wind_dir_deg: 269.6 };

  it("give cloud cover in percent, wind in kilometres per hour and its direction in degrees", () => {
    expect(readingFacts("weather", reading)).toEqual([
      { label: "Cloud cover", value: "40%" },
      { label: "Wind speed", value: "22.0 km/h" },
      { label: "Wind direction", value: "270°" },
    ]);
  });

  it("fit one table cell", () => {
    expect(formatReading("weather", reading)).toBe("40% cloud · 22.0 km/h · 270°");
  });
});

describe("a reading that lacks the sensor values", () => {
  it.each(["thermal", "optical", "radar", "weather"] as const)(
    "shows a dash for each missing value of %s",
    (sensor) => {
      const facts = readingFacts(sensor, {});

      expect(facts.every((fact) => fact.value === "–")).toBe(true);
      expect(formatReading(sensor, {})).toContain("–");
    },
  );
});

describe("confidence and data size", () => {
  it("write confidence as a whole percent", () => {
    expect(formatConfidence(0.386)).toBe("39%");
    expect(formatConfidence(1)).toBe("100%");
  });

  it("writes the data size in megabytes", () => {
    expect(formatDataSize(40)).toBe("40.0 MB");
  });
});
