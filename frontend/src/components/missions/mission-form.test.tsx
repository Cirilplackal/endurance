// Component tests for MissionForm: validation beside the field, the body it submits, and keyboard use.
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { WATCHED_REGIONS } from "@/lib/regions";

import { MissionForm, objectiveError } from "./mission-form";

const AMAZON = WATCHED_REGIONS.find((r) => r.name === "Amazon basin")!;

function setup(onSubmit = vi.fn().mockResolvedValue(true), error: string | null = null) {
  render(<MissionForm onSubmit={onSubmit} busy={false} error={error} />);
  return onSubmit;
}

describe("objectiveError", () => {
  it("accepts a normal objective", () => {
    expect(objectiveError("Track the fires.")).toBeNull();
  });

  it("refuses an empty or blank objective", () => {
    expect(objectiveError("")).toMatch(/Enter an objective/);
    expect(objectiveError("   \n")).toMatch(/Enter an objective/);
  });

  it("refuses an objective over 2000 characters", () => {
    expect(objectiveError("x".repeat(2001))).toMatch(/2000 characters/);
    expect(objectiveError("x".repeat(2000))).toBeNull();
  });
});

describe("MissionForm", () => {
  it("shows no error before the first submit", () => {
    setup();

    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("blocks an empty objective and shows the error beside the field", () => {
    const onSubmit = setup();

    fireEvent.click(screen.getByRole("button", { name: "Create mission" }));

    const field = screen.getByLabelText("Objective");
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("Enter an objective");
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveAccessibleDescription(/Enter an objective/);
  });

  it("clears the error once the objective is typed", async () => {
    setup();
    fireEvent.click(screen.getByRole("button", { name: "Create mission" }));

    await userEvent.type(screen.getByLabelText("Objective"), "Track the fires.");

    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("submits the trimmed objective with the default region and priority", async () => {
    const onSubmit = setup();

    await userEvent.type(screen.getByLabelText("Objective"), "  Track the fires.  ");
    fireEvent.click(screen.getByRole("button", { name: "Create mission" }));

    await waitFor(() => expect(onSubmit).toHaveBeenCalledOnce());
    expect(onSubmit).toHaveBeenCalledWith({
      objective: "Track the fires.",
      region_bbox: WATCHED_REGIONS[0].bbox,
      priority: "normal",
    });
  });

  it("clears the objective after a mission is created", async () => {
    setup();
    await userEvent.type(screen.getByLabelText("Objective"), "Track the fires.");

    fireEvent.click(screen.getByRole("button", { name: "Create mission" }));

    await waitFor(() => expect(screen.getByLabelText("Objective")).toHaveValue(""));
  });

  it("keeps the objective when the backend refuses it", async () => {
    setup(vi.fn().mockResolvedValue(false));
    await userEvent.type(screen.getByLabelText("Objective"), "Track the fires.");

    fireEvent.click(screen.getByRole("button", { name: "Create mission" }));

    await waitFor(() => expect(screen.getByLabelText("Objective")).toHaveValue("Track the fires."));
  });

  it("chooses the region and the priority with the keyboard alone", async () => {
    const onSubmit = setup();
    await userEvent.type(screen.getByLabelText("Objective"), "Check the smoke.");

    // Open the region select with the keyboard, move to Amazon basin, choose it.
    screen.getByLabelText("Region").focus();
    await userEvent.keyboard("{Enter}");
    await userEvent.keyboard("{ArrowDown}{Enter}");
    screen.getByLabelText("Priority").focus();
    await userEvent.keyboard("{Enter}");
    await userEvent.keyboard("{ArrowDown}{Enter}");
    fireEvent.click(screen.getByRole("button", { name: "Create mission" }));

    await waitFor(() => expect(onSubmit).toHaveBeenCalledOnce());
    expect(onSubmit.mock.calls[0][0]).toMatchObject({
      region_bbox: AMAZON.bbox,
      priority: "high",
    });
  });

  it("lists the eight watched regions", async () => {
    setup();

    screen.getByLabelText("Region").focus();
    await userEvent.keyboard("{Enter}");

    expect(await screen.findAllByRole("option")).toHaveLength(WATCHED_REGIONS.length);
  });

  it("shows a backend failure under the button", () => {
    setup(undefined, "Could not create the mission. Check that the backend is running, then retry.");

    expect(screen.getByRole("alert")).toHaveTextContent("Could not create the mission");
  });

  it("disables the button while a request is on its way", () => {
    render(<MissionForm onSubmit={vi.fn()} busy error={null} />);

    expect(screen.getByRole("button", { name: "Create mission" })).toBeDisabled();
  });
});
