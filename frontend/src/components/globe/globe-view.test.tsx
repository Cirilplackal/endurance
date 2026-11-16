// Unit tests for GlobeView. The Cesium scene needs WebGL, so it is replaced by a stub.
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { GlobeView } from "./globe-view";

const dynamicOptions = vi.hoisted(() => ({ ssr: true as boolean | undefined }));

vi.mock("next/dynamic", () => ({
  default: (_load: unknown, options: { ssr?: boolean }) => {
    dynamicOptions.ssr = options.ssr;
    return function GlobeSceneStub() {
      return <div data-testid="globe-scene" />;
    };
  },
}));

describe("GlobeView", () => {
  it("renders the scene inside a labelled region", () => {
    render(<GlobeView />);

    expect(screen.getByRole("region", { name: "Globe" })).toContainElement(
      screen.getByTestId("globe-scene"),
    );
  });

  it("fills its parent on the canvas background", () => {
    render(<GlobeView />);

    expect(screen.getByRole("region", { name: "Globe" })).toHaveClass("h-full", "w-full", "bg-canvas");
  });

  it("loads the scene in the browser only", () => {
    render(<GlobeView />);

    expect(dynamicOptions.ssr).toBe(false);
  });

  it("shows a Simulated tag on the globe", () => {
    render(<GlobeView />);

    expect(screen.getByRole("region", { name: "Globe" })).toHaveTextContent("Simulated");
  });

  it("shows the asset and hotspot count line on the globe", () => {
    render(<GlobeView />);

    expect(screen.getByRole("region", { name: "Globe" })).toHaveTextContent(/assets · .* hotspots/);
  });
});
