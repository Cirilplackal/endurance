// Component tests for MissionDetail: the plan tag, the failed-safety state and a failed mission.
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { FAILED_SAFETY, makeMission, makePlan } from "@/lib/mission-factory";

import { MissionDetail } from "./mission-detail";

const asset = (id: number) => ({ 1: "ORN-01", 3: "PGS-03" })[id] ?? `SAT ${id}`;
const target = () => undefined;

function show(mission = makeMission()) {
  render(<MissionDetail mission={mission} asset={asset} target={target} />);
}

describe("MissionDetail", () => {
  it("shows the objective, status, region, priority and sensors", () => {
    show();

    expect(screen.getByRole("heading", { name: /northern California/ })).toBeInTheDocument();
    expect(screen.getByText("Awaiting approval")).toBeInTheDocument();
    expect(screen.getByText("W -130 S 34 E -114 N 46")).toBeInTheDocument();
    expect(screen.getByText("High")).toBeInTheDocument();
    expect(screen.getByText("thermal, optical")).toBeInTheDocument();
  });

  it("tags a model plan Generated and a fallback plan Rule-based", () => {
    show(makeMission({ plan: makePlan({ planner: "llm" }) }));
    expect(screen.getByText("Generated")).toBeInTheDocument();
    expect(screen.queryByText("Rule-based")).not.toBeInTheDocument();
  });

  it("tags a fallback plan Rule-based and not Generated", () => {
    show(makeMission({ plan: makePlan({ planner: "greedy_fallback" }) }));

    expect(screen.getByText("Rule-based")).toBeInTheDocument();
    expect(screen.queryByText("Generated")).not.toBeInTheDocument();
  });

  it("labels the mission Simulated", () => {
    show();

    expect(screen.getByText("Simulated")).toBeInTheDocument();
  });

  it("shows the plan summary and one table row per assignment", () => {
    show();

    expect(screen.getByText("Two looks at the strongest fires.")).toBeInTheDocument();
    expect(screen.getAllByRole("row")).toHaveLength(3);
  });

  it("shows a passed safety check without issues", () => {
    show();

    expect(screen.getByText("Safety check passed")).toBeInTheDocument();
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
  });

  it("lists each failed safety issue in plain words", () => {
    show(makeMission({ safety: FAILED_SAFETY }));

    expect(screen.getByText("Safety check failed")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Assignment 2 (ORN-01): Battery too low. Battery would fall to 8.0%, at or below the 10% minimum.",
      ),
    ).toBeInTheDocument();
  });

  it("lists every issue when there are several", () => {
    show(
      makeMission({
        safety: {
          passed: false,
          issues: [
            { code: "no_pass", assignment_index: 0, detail: "No pass of satellite 3 starts then." },
            { code: "storage_full", assignment_index: 1, detail: "Storage would reach 105%." },
          ],
        },
      }),
    );

    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByText(/Assignment 1 \(PGS-03\): No pass at that time\./)).toBeInTheDocument();
    expect(screen.getByText(/Assignment 2 \(ORN-01\): Storage full\./)).toBeInTheDocument();
  });

  it("shows why a failed mission failed", () => {
    show(
      makeMission({
        status: "failed",
        plan: null,
        safety: null,
        spec: null,
        error: "No satellite with a required sensor has a pass over a hotspot in this region.",
      }),
    );

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Mission failed");
    expect(alert).toHaveTextContent("No satellite with a required sensor has a pass");
    expect(screen.queryByText("There is no plan yet.")).not.toBeInTheDocument();
  });

  it("says a failed mission has no recorded reason rather than showing nothing", () => {
    show(makeMission({ status: "failed", plan: null, safety: null, error: null }));

    expect(screen.getByRole("alert")).toHaveTextContent("No reason was recorded.");
  });

  it("says the agents are planning while there is no plan", () => {
    show(makeMission({ status: "planning", plan: null, safety: null, spec: null }));

    expect(screen.getByText(/The agents are planning/)).toBeInTheDocument();
    expect(screen.getByText("Not chosen yet")).toBeInTheDocument();
  });

  it("shows the decision note and the report of a finished mission", () => {
    show(
      makeMission({
        status: "completed",
        decision_note: "Go ahead.",
        report: { summary: "Stub report: the mission ran to its end.", observations: 0 },
      }),
    );

    expect(screen.getByText("Go ahead.")).toBeInTheDocument();
    expect(screen.getByText("Stub report: the mission ran to its end.")).toBeInTheDocument();
  });
});
