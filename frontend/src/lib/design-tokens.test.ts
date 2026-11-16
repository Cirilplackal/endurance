// Unit tests for reading the globe's colour variables from the document.
import { afterEach, describe, expect, it } from "vitest";

import { readGlobeColour } from "./design-tokens";

describe("readGlobeColour", () => {
  afterEach(() => {
    document.documentElement.removeAttribute("style");
  });

  it("returns the value of the matching CSS variable", () => {
    document.documentElement.style.setProperty("--globe-land", " #171b21 ");

    expect(readGlobeColour("land")).toBe("#171b21");
  });

  it("throws when the variable is not defined", () => {
    expect(() => readGlobeColour("outline")).toThrow("--globe-outline");
  });
});
