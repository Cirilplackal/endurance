// Component tests for the Missions page: create, watch, and approve or reject, with the API replaced.
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeFleet } from "@/lib/fleet-factory";
import { FAILED_SAFETY, makeAuditEvent, makeMission, makeObservation } from "@/lib/mission-factory";
import { useFleetStore } from "@/stores/fleet";
import { useHotspotStore } from "@/stores/hotspots";
import { useMissionStore } from "@/stores/missions";
import type { Mission } from "@/types/mission";

import { MissionsWorkspace } from "./missions-workspace";

const api = vi.hoisted(() => ({
  getMissions: vi.fn(),
  getMission: vi.fn(),
  createMission: vi.fn(),
  decideMission: vi.fn(),
  getObservations: vi.fn(),
  getAudit: vi.fn(),
}));

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  ...api,
}));

// The Cesium scene needs WebGL; the page only reserves the area for it.
vi.mock("@/components/globe/globe-view", () => ({ GlobeView: () => <div data-testid="globe" /> }));

beforeEach(() => {
  Object.values(api).forEach((mock) => mock.mockReset());
  api.getObservations.mockResolvedValue({ observations: [] });
  api.getAudit.mockResolvedValue({ events: [] });
  api.getMissions.mockResolvedValue({ missions: [] });
  useMissionStore.setState({ missions: null, openId: null, busy: false, error: null, actionError: null });
  useFleetStore.setState({ fleet: makeFleet() });
  useHotspotStore.setState({ hotspots: [] });
});

afterEach(() => {
  vi.useRealTimers();
});

/** Opens `mission` as if it had been loaded: in the store, and in what the backend lists. */
function openMission(mission: Mission) {
  api.getMissions.mockResolvedValue({ missions: [mission] });
  useMissionStore.setState({ missions: [mission], openId: mission.id });
}

describe("MissionsWorkspace", () => {
  it("loads the missions and shows an empty list", async () => {
    render(<MissionsWorkspace />);

    expect(await screen.findByText(/No missions yet/)).toBeInTheDocument();
    expect(screen.getByText(/Select a mission, or create one/)).toBeInTheDocument();
  });

  it("creates a mission, opens it in planning and shows its plan once it is ready", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    api.createMission.mockResolvedValue(makeMission({ status: "planning", plan: null, safety: null, spec: null }));
    api.getMission.mockResolvedValue(makeMission());
    render(<MissionsWorkspace />);
    await screen.findByText(/No missions yet/);

    fireEvent.change(screen.getByLabelText("Objective"), {
      target: { value: "Track the active fire fronts in northern California." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create mission" }));

    expect(await screen.findByText(/The agents are planning/)).toBeInTheDocument();
    expect(api.createMission).toHaveBeenCalledOnce();

    // The open mission is polled every 2 seconds until it stops changing.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2_000);
    });

    expect(await screen.findByText("Two looks at the strongest fires.", { selector: "p.text-ink-2" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve plan" })).toBeEnabled();
  });

  it("stops polling once the mission reaches an end state", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    openMission(makeMission({ status: "completed" }));
    render(<MissionsWorkspace />);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
    });

    expect(api.getMission).not.toHaveBeenCalled();
  });

  it("approves the plan and shows the mission executing", async () => {
    openMission(makeMission());
    api.decideMission.mockResolvedValue(makeMission({ status: "executing", decision_note: null }));
    render(<MissionsWorkspace />);

    await userEvent.click(screen.getByRole("button", { name: "Approve plan" }));

    await waitFor(() => expect(api.decideMission).toHaveBeenCalledWith(8, { decision: "approve" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Approval" })).not.toBeInTheDocument());
    expect(screen.getAllByText("Executing").length).toBeGreaterThan(0);
  });

  it("rejects through the dialog with a note and shows the mission rejected", async () => {
    openMission(makeMission());
    api.decideMission.mockResolvedValue(makeMission({ status: "rejected", decision_note: "Wrong region." }));
    render(<MissionsWorkspace />);

    await userEvent.click(screen.getByRole("button", { name: "Reject" }));
    await userEvent.type(await screen.findByLabelText("Note (optional)"), "Wrong region.");
    await userEvent.click(screen.getByRole("button", { name: "Reject mission" }));

    await waitFor(() =>
      expect(api.decideMission).toHaveBeenCalledWith(8, { decision: "reject", note: "Wrong region." }),
    );
    expect(await screen.findByText("Wrong region.")).toBeInTheDocument();
  });

  it("disables Approve plan when the safety check failed", () => {
    openMission(makeMission({ safety: FAILED_SAFETY }));
    render(<MissionsWorkspace />);

    expect(screen.getByRole("button", { name: "Approve plan" })).toBeDisabled();
    expect(screen.getByText("Safety check failed")).toBeInTheDocument();
  });

  it("shows no approval bar while the mission is still planning", () => {
    openMission(makeMission({ status: "planning", plan: null, safety: null, spec: null }));
    render(<MissionsWorkspace />);

    expect(screen.queryByRole("button", { name: "Approve plan" })).not.toBeInTheDocument();
  });

  it("shows a failed mission with its reason and no approval bar", () => {
    openMission(makeMission({ status: "failed", plan: null, safety: null, error: "No pass in this region." }));
    render(<MissionsWorkspace />);

    expect(screen.getByRole("alert")).toHaveTextContent("No pass in this region.");
    expect(screen.queryByRole("button", { name: "Approve plan" })).not.toBeInTheDocument();
  });

  it("uses the callsign from the fleet for each asset in the plan", () => {
    openMission(makeMission());
    render(<MissionsWorkspace />);

    expect(screen.getByText("PGS-03")).toBeInTheDocument();
    expect(screen.getByText("ORN-01")).toBeInTheDocument();
  });

  it("has exactly one primary button and one blue element on the page", () => {
    openMission(makeMission());
    const { container } = render(<MissionsWorkspace />);

    const primary = [...container.querySelectorAll("button")].filter((b) => b.className.includes("bg-ink-1"));
    expect(primary).toHaveLength(1);
    expect(container.querySelectorAll(".bg-signal-select")).toHaveLength(1);
  });

  it("closes the open mission when the page is left", () => {
    openMission(makeMission());
    const { unmount } = render(<MissionsWorkspace />);

    unmount();

    expect(useMissionStore.getState().openId).toBeNull();
  });
});

describe("MissionsWorkspace captures and timeline", () => {
  const completed = () => makeMission({ id: 8, status: "completed" });
  /** A cell of the capture table; the plan table repeats some of the same text. */
  const captureCell = async (text: string) =>
    within(await screen.findByRole("table", { name: "Captures" })).getByText(text);

  beforeEach(() => {
    useMissionStore.setState({ observations: {}, events: {}, selectedCaptureId: null, replayId: null });
    useFleetStore.setState({ selectedSatelliteId: null });
    useHotspotStore.setState({ selectedHotspotId: null });
  });

  it("shows one line of text in place of the capture table before execution", async () => {
    openMission(makeMission({ id: 8, status: "awaiting_approval" }));
    render(<MissionsWorkspace />);

    expect(await screen.findByText(/No captures yet/)).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "Captures" })).not.toBeInTheDocument();
  });

  it("lists the captures of the open mission, and a new one as it arrives", async () => {
    openMission(completed());
    api.getObservations.mockResolvedValue({ observations: [makeObservation({ id: 1, captured_at_min: 10 })] });
    useMissionStore.setState({ observations: { 8: [makeObservation({ id: 1, captured_at_min: 10 })] } });
    render(<MissionsWorkspace />);
    const captureRows = () => within(screen.getByRole("table", { name: "Captures" })).getAllByRole("row");
    await screen.findByRole("table", { name: "Captures" });
    expect(captureRows()).toHaveLength(2);

    act(() =>
      useMissionStore.getState().applyEvent(8, {
        type: "capture",
        at: "2026-11-17T12:00:00Z",
        data: { observation: makeObservation({ id: 2, callsign: "ORN-01", captured_at_min: 20 }) },
      }),
    );

    expect(screen.getByRole("table", { name: "Captures" })).toHaveTextContent("ORN-01");
    expect(captureRows()).toHaveLength(3);
  });

  it("shows the timeline of the open mission", async () => {
    openMission(completed());
    render(<MissionsWorkspace />);
    await screen.findByText(/No events yet/);

    act(() =>
      useMissionStore.getState().applyEvent(8, {
        type: "status_changed",
        at: "2026-11-17T12:00:05Z",
        data: { status: "executing", previous: "awaiting_approval" },
      }),
    );

    expect(screen.getByText("Status Awaiting approval → Executing")).toBeInTheDocument();
    expect(screen.getByText("12:00:05Z")).toBeInTheDocument();
  });

  it("shows the selected capture in the inspector and selects its asset and hotspot", async () => {
    openMission(completed());
    const capture = makeObservation({ id: 1, satellite_id: 3, hotspot_id: 130102, callsign: "PGS-03" });
    api.getObservations.mockResolvedValue({ observations: [capture] });
    useMissionStore.setState({ observations: { 8: [capture] } });
    render(<MissionsWorkspace />);
    expect(screen.getByText("Select a capture to see its detail.")).toBeInTheDocument();

    await userEvent.click(await captureCell("Hotspot 130102"));

    expect(screen.getByText("Capture 1 · PGS-03")).toBeInTheDocument();
    expect(useFleetStore.getState().selectedSatelliteId).toBe(3);
    expect(useHotspotStore.getState().selectedHotspotId).toBe(130102);
  });

  it("clears the inspector when the selection is cleared", async () => {
    openMission(completed());
    const capture = makeObservation({ id: 1 });
    api.getObservations.mockResolvedValue({ observations: [capture] });
    useMissionStore.setState({ observations: { 8: [capture] } });
    render(<MissionsWorkspace />);
    await userEvent.click(await captureCell("Hotspot 130102"));

    await userEvent.click(screen.getByRole("button", { name: "Clear selection" }));

    expect(screen.getByText("Select a capture to see its detail.")).toBeInTheDocument();
  });

  it("shows the audit trail of the open mission, with its payload on demand", async () => {
    openMission(completed());
    const event = makeAuditEvent({ id: 3, summary: "find_passes: ok (190.0 ms)" });
    api.getAudit.mockResolvedValue({ events: [event] });
    useMissionStore.setState({ audit: { 8: [event] } });
    render(<MissionsWorkspace />);

    const table = await screen.findByRole("table", { name: "Audit events" });
    expect(within(table).getByText("find_passes: ok (190.0 ms)")).toBeInTheDocument();
    expect(screen.queryByText(/"outcome"/)).not.toBeInTheDocument();

    await userEvent.click(within(table).getByRole("button", { name: "12:00:05.123Z" }));

    expect(screen.getByText(/"outcome": "ok"/)).toBeInTheDocument();
  });

  it("says nothing has been recorded for a mission with no audit events", async () => {
    openMission(completed());
    useMissionStore.setState({ audit: {} });
    render(<MissionsWorkspace />);

    expect(await screen.findByText(/Nothing has been recorded/)).toBeInTheDocument();
  });
});
