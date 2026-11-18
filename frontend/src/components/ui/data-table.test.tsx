// Unit tests for the DataTable primitive: empty state, alignment, mono values and selection.
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { type Column, DataTable } from "./data-table";

interface Row {
  id: number;
  name: string;
  value: number;
}

const COLUMNS: readonly Column<Row>[] = [
  { key: "name", header: "Name", render: (r) => r.name },
  { key: "value", header: "Value", align: "right", render: (r) => r.value.toFixed(1) },
];
const ROWS: Row[] = [
  { id: 1, name: "alpha", value: 1 },
  { id: 2, name: "beta", value: 22.5 },
];

function table(props: Partial<Parameters<typeof DataTable<Row>>[0]> = {}) {
  return (
    <DataTable
      label="Things"
      columns={COLUMNS}
      rows={ROWS}
      rowKey={(r) => r.id}
      empty="Nothing here."
      {...props}
    />
  );
}

describe("DataTable", () => {
  it("shows one line of text, and no grid, without rows", () => {
    render(table({ rows: [] }));

    expect(screen.getByText("Nothing here.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("shows a header per column and a row per item", () => {
    render(table());

    expect(screen.getAllByRole("columnheader").map((h) => h.textContent)).toEqual(["Name", "Value"]);
    expect(screen.getAllByRole("row")).toHaveLength(3);
  });

  it("sets its values in the mono font", () => {
    render(table());

    expect(screen.getByRole("table")).toHaveClass("font-mono");
  });

  it("right-aligns a numeric column, header and cells", () => {
    render(table());

    expect(screen.getByRole("columnheader", { name: "Value" })).toHaveClass("text-right");
    expect(screen.getByRole("cell", { name: "22.5" })).toHaveClass("text-right");
    expect(screen.getByRole("cell", { name: "beta" })).not.toHaveClass("text-right");
  });

  it("is not selectable without onSelect", () => {
    render(table());

    expect(within(screen.getByRole("table")).getAllByRole("row")[1]).not.toHaveAttribute("tabindex");
  });

  it("selects a row on click, Enter and Space", async () => {
    const onSelect = vi.fn();
    render(table({ onSelect }));
    const row = screen.getByRole("cell", { name: "beta" }).closest("tr") as HTMLElement;

    await userEvent.click(row);
    row.focus();
    await userEvent.keyboard("{Enter}");
    await userEvent.keyboard(" ");

    expect(onSelect).toHaveBeenCalledTimes(3);
    expect(onSelect).toHaveBeenCalledWith(ROWS[1]);
  });

  it("marks the selected row", () => {
    render(table({ selectedKey: 2, onSelect: vi.fn() }));

    const rows = screen.getAllByRole("row");
    expect(rows[1]).not.toHaveAttribute("aria-current");
    expect(rows[2]).toHaveAttribute("aria-current", "true");
  });
});
