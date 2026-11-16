// Unit tests for the fleet store: refresh results, link status and selection.
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api";
import { makeFleet } from "@/lib/fleet-factory";

import { useFleetStore } from "./fleet";

const api = vi.hoisted(() => ({ getFleet: vi.fn(), getHealth: vi.fn() }));

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  ...api,
}));

const unreachable = () => new ApiError("The backend did not answer.", "unreachable", 0);

beforeEach(() => {
  api.getFleet.mockReset();
  api.getHealth.mockReset();
  useFleetStore.setState({
    fleet: null,
    selectedSatelliteId: null,
    link: "checking",
    loading: false,
    error: null,
  });
});

describe("useFleetStore.refresh", () => {
  it("stores the fleet and reports the link as nominal", async () => {
    api.getFleet.mockResolvedValue(makeFleet());
    api.getHealth.mockResolvedValue({ db: "ok", ollama: "down", mcp: "ok" });

    await useFleetStore.getState().refresh();

    const state = useFleetStore.getState();
    expect(state.fleet?.satellites).toHaveLength(4);
    expect(state.link).toBe("nominal");
    expect(state.error).toBeNull();
  });

  it("reports the link as down when the database is down", async () => {
    api.getFleet.mockResolvedValue(makeFleet());
    api.getHealth.mockResolvedValue({ db: "down", ollama: "ok", mcp: "ok" });

    await useFleetStore.getState().refresh();

    expect(useFleetStore.getState().link).toBe("down");
  });

  it("sets an error line and a down link when the backend is unreachable", async () => {
    api.getFleet.mockRejectedValue(unreachable());
    api.getHealth.mockRejectedValue(unreachable());

    await useFleetStore.getState().refresh();

    const state = useFleetStore.getState();
    expect(state.link).toBe("down");
    expect(state.error).toContain("Could not load the fleet");
    expect(state.fleet).toBeNull();
  });

  it("clears a selection whose satellite is gone", async () => {
    useFleetStore.setState({ selectedSatelliteId: 99 });
    api.getFleet.mockResolvedValue(makeFleet());
    api.getHealth.mockResolvedValue({ db: "ok", ollama: "ok", mcp: "ok" });

    await useFleetStore.getState().refresh();

    expect(useFleetStore.getState().selectedSatelliteId).toBeNull();
  });

  it("keeps a selection that still exists", async () => {
    useFleetStore.setState({ selectedSatelliteId: 2 });
    api.getFleet.mockResolvedValue(makeFleet());
    api.getHealth.mockResolvedValue({ db: "ok", ollama: "ok", mcp: "ok" });

    await useFleetStore.getState().refresh();

    expect(useFleetStore.getState().selectedSatelliteId).toBe(2);
  });
});

describe("useFleetStore.select", () => {
  it("sets and clears the selected satellite", () => {
    useFleetStore.getState().select(3);
    expect(useFleetStore.getState().selectedSatelliteId).toBe(3);

    useFleetStore.getState().select(null);
    expect(useFleetStore.getState().selectedSatelliteId).toBeNull();
  });
});
