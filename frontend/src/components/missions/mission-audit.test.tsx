// Unit tests for the audit trail view: rows, mono times, and the payload shown on demand.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { makeAuditEvent } from "@/lib/mission-factory";

import { MissionAudit } from "./mission-audit";

const EVENTS = [
  makeAuditEvent({
    id: 1,
    kind: "state_change",
    actor: "system",
    summary: "Status draft -> planning",
    payload: { from: "draft", to: "planning" },
    created_at: "2026-11-19T12:00:00.100Z",
  }),
  makeAuditEvent({ id: 2, created_at: "2026-11-19T12:00:05.123Z" }),
  makeAuditEvent({
    id: 3,
    kind: "human_decision",
    actor: "operator",
    summary: "Rejected the plan. Note: Too many satellites.",
    payload: { decision: "reject", note: "Too many satellites." },
    created_at: "2026-11-19T12:00:09.000Z",
  }),
];

describe("MissionAudit", () => {
  it("says so in one line when nothing is recorded", () => {
    render(<MissionAudit events={[]} />);

    expect(screen.getByText(/Nothing has been recorded/)).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("has the columns time, kind, actor and summary", () => {
    render(<MissionAudit events={EVENTS} />);

    expect(screen.getAllByRole("columnheader").map((h) => h.textContent)).toEqual([
      "Time (UTC)",
      "Kind",
      "Actor",
      "Summary",
    ]);
  });

  it("lists one row per event in the order given, with kind, actor and summary", () => {
    render(<MissionAudit events={EVENTS} />);

    const rows = screen.getAllByRole("row").slice(1);
    expect(rows).toHaveLength(3);
    expect(rows[0]).toHaveTextContent("State change");
    expect(rows[0]).toHaveTextContent("system");
    expect(rows[0]).toHaveTextContent("Status draft -> planning");
    expect(rows[1]).toHaveTextContent("Tool call");
    expect(rows[1]).toHaveTextContent("find_passes");
    expect(rows[2]).toHaveTextContent("Decision");
    expect(rows[2]).toHaveTextContent("operator");
  });

  it("writes each time in the mono font, to the millisecond", () => {
    render(<MissionAudit events={EVENTS} />);

    expect(screen.getByRole("button", { name: "12:00:05.123Z" })).toHaveClass("font-mono");
  });

  it("shows no payload until a row is opened", () => {
    render(<MissionAudit events={EVENTS} />);

    expect(screen.queryByText(/"decision"/)).not.toBeInTheDocument();
    const buttons = screen.getAllByRole("button");
    expect(buttons.every((b) => b.getAttribute("aria-expanded") === "false")).toBe(true);
  });

  it("shows the payload of a row when its time is pressed, in mono, and hides it again", async () => {
    render(<MissionAudit events={EVENTS} />);
    const button = screen.getByRole("button", { name: "12:00:09.000Z" });

    await userEvent.click(button);

    const payload = screen.getByText(/"decision": "reject"/);
    expect(payload).toHaveClass("font-mono");
    expect(payload).toHaveTextContent("Too many satellites.");
    expect(button).toHaveAttribute("aria-expanded", "true");

    await userEvent.click(button);
    expect(screen.queryByText(/"decision"/)).not.toBeInTheDocument();
  });

  it("opens one row without opening the others", async () => {
    render(<MissionAudit events={EVENTS} />);

    await userEvent.click(screen.getByRole("button", { name: "12:00:00.100Z" }));

    expect(screen.getByText(/"to": "planning"/)).toBeInTheDocument();
    expect(screen.queryByText(/"attempts"/)).not.toBeInTheDocument();
    const table = screen.getByRole("table", { name: "Audit events" });
    expect(within(table).getAllByRole("row")).toHaveLength(5);
  });
});
