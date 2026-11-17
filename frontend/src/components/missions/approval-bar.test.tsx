// Component tests for ApprovalBar: approve, blocked approval, and the reject dialog with its keyboard use.
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ApprovalBar } from "./approval-bar";

function setup(overrides: Partial<Parameters<typeof ApprovalBar>[0]> = {}) {
  const onApprove = vi.fn();
  const onReject = vi.fn();
  render(
    <ApprovalBar
      summary="Two looks at the strongest fires."
      blockedReason={null}
      busy={false}
      onApprove={onApprove}
      onReject={onReject}
      {...overrides}
    />,
  );
  return { onApprove, onReject };
}

describe("ApprovalBar", () => {
  it("shows the plan summary and a blue square", () => {
    setup();

    expect(screen.getByText("Two looks at the strongest fires.")).toBeInTheDocument();
    expect(document.querySelectorAll(".bg-signal-select")).toHaveLength(1);
  });

  it("approves with one click", () => {
    const { onApprove } = setup();

    fireEvent.click(screen.getByRole("button", { name: "Approve plan" }));

    expect(onApprove).toHaveBeenCalledOnce();
  });

  it("makes Approve plan the only primary button", () => {
    setup();

    const primary = screen.getAllByRole("button").filter((b) => b.className.includes("bg-ink-1"));
    expect(primary.map((b) => b.textContent)).toEqual(["Approve plan"]);
  });

  it("disables Approve plan and says why when it is blocked", () => {
    const { onApprove } = setup({ blockedReason: "The safety check failed, so this plan cannot be approved." });

    const approve = screen.getByRole("button", { name: "Approve plan" });
    fireEvent.click(approve);

    expect(approve).toBeDisabled();
    expect(onApprove).not.toHaveBeenCalled();
    expect(screen.getByText(/safety check failed/)).toBeInTheDocument();
  });

  it("still lets the operator reject a blocked plan", () => {
    setup({ blockedReason: "The safety check failed, so this plan cannot be approved." });

    expect(screen.getByRole("button", { name: "Reject" })).toBeEnabled();
  });

  it("disables both buttons while a decision is on its way", () => {
    setup({ busy: true });

    expect(screen.getByRole("button", { name: "Approve plan" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Reject" })).toBeDisabled();
  });
});

describe("the reject dialog", () => {
  it("opens from Reject and asks for confirmation without rejecting yet", async () => {
    const { onReject } = setup();

    await userEvent.click(screen.getByRole("button", { name: "Reject" }));

    expect(await screen.findByRole("dialog", { name: "Reject this plan?" })).toBeInTheDocument();
    expect(onReject).not.toHaveBeenCalled();
  });

  it("rejects with the trimmed note", async () => {
    const { onReject } = setup();
    await userEvent.click(screen.getByRole("button", { name: "Reject" }));

    await userEvent.type(await screen.findByLabelText("Note (optional)"), "  Wrong region.  ");
    await userEvent.click(screen.getByRole("button", { name: "Reject mission" }));

    expect(onReject).toHaveBeenCalledExactlyOnceWith("Wrong region.");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("rejects without a note", async () => {
    const { onReject } = setup();
    await userEvent.click(screen.getByRole("button", { name: "Reject" }));

    await userEvent.click(await screen.findByRole("button", { name: "Reject mission" }));

    expect(onReject).toHaveBeenCalledExactlyOnceWith("");
  });

  it("closes on Cancel without rejecting", async () => {
    const { onReject } = setup();
    await userEvent.click(screen.getByRole("button", { name: "Reject" }));

    await userEvent.click(await screen.findByRole("button", { name: "Cancel" }));

    expect(onReject).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("works by keyboard alone and returns focus to Reject on Escape", async () => {
    const { onReject } = setup();
    const trigger = screen.getByRole("button", { name: "Reject" });
    trigger.focus();

    await userEvent.keyboard("{Enter}");
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
    // Focus moves into the dialog and stays there.
    expect(screen.getByRole("dialog").contains(document.activeElement)).toBe(true);

    await userEvent.keyboard("{Escape}");

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(trigger).toHaveFocus();
    expect(onReject).not.toHaveBeenCalled();
  });

  it("returns focus to Reject after Cancel", async () => {
    setup();
    const trigger = screen.getByRole("button", { name: "Reject" });
    await userEvent.click(trigger);

    await userEvent.click(await screen.findByRole("button", { name: "Cancel" }));

    await waitFor(() => expect(trigger).toHaveFocus());
  });

  it("forgets a note that was typed and cancelled", async () => {
    setup();
    await userEvent.click(screen.getByRole("button", { name: "Reject" }));
    await userEvent.type(await screen.findByLabelText("Note (optional)"), "Draft note");
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));

    await userEvent.click(screen.getByRole("button", { name: "Reject" }));

    expect(await screen.findByLabelText("Note (optional)")).toHaveValue("");
  });
});
