// Unit tests for the mission helpers: end states, the approval rule, issue sentences and formats.
import { describe, expect, it } from "vitest";

import { FAILED_SAFETY, makeMission, makePlan } from "./mission-factory";
import {
  canApprove,
  describeIssue,
  formatBbox,
  formatCreated,
  isEndState,
  MISSION_STATUS,
  plannerKind,
} from "./missions";

describe("isEndState", () => {
  it.each(["completed", "rejected", "failed"] as const)("treats %s as an end state", (status) => {
    expect(isEndState(status)).toBe(true);
  });

  it.each(["draft", "planning", "awaiting_approval", "executing"] as const)(
    "treats %s as still moving",
    (status) => {
      expect(isEndState(status)).toBe(false);
    },
  );

  it("has a mark for every status", () => {
    expect(Object.keys(MISSION_STATUS)).toHaveLength(7);
  });
});

describe("canApprove", () => {
  it("allows a passed plan that is awaiting approval", () => {
    expect(canApprove(makeMission())).toBe(true);
  });

  it("refuses a plan whose safety check failed", () => {
    expect(canApprove(makeMission({ safety: FAILED_SAFETY }))).toBe(false);
  });

  it("refuses a mission that is not awaiting approval", () => {
    expect(canApprove(makeMission({ status: "planning" }))).toBe(false);
    expect(canApprove(makeMission({ status: "completed" }))).toBe(false);
  });

  it("refuses a mission with no plan, no safety report or an empty plan", () => {
    expect(canApprove(makeMission({ plan: null }))).toBe(false);
    expect(canApprove(makeMission({ safety: null }))).toBe(false);
    expect(canApprove(makeMission({ plan: makePlan({ assignments: [] }) }))).toBe(false);
  });
});

describe("plannerKind", () => {
  it("calls a model plan generated and a fallback plan rule-based", () => {
    expect(plannerKind("llm")).toBe("generated");
    expect(plannerKind("greedy_fallback")).toBe("rule-based");
  });
});

describe("describeIssue", () => {
  const asset = (id: number) => `PGS-0${id}`;

  it("names the assignment, the satellite, the rule and the backend detail", () => {
    const text = describeIssue(FAILED_SAFETY.issues[0], asset, () => 3);

    expect(text).toBe(
      "Assignment 2 (PGS-03): Battery too low. Battery would fall to 8.0%, at or below the 10% minimum.",
    );
  });

  it("leaves the satellite out when the assignment is unknown", () => {
    expect(describeIssue(FAILED_SAFETY.issues[0], asset, () => undefined)).toMatch(
      /^Assignment 2: Battery too low\./,
    );
  });
});

describe("formats", () => {
  it("writes a region with its four edges in degrees", () => {
    expect(formatBbox([-130, 34, -114, 46])).toBe("W -130 S 34 E -114 N 46");
  });

  it("writes the created time in UTC", () => {
    expect(formatCreated(makeMission())).toBe("2026-11-17 15:37Z");
  });
});
