// DataTable: 11 px headers in `ink-3`, `line-faint` row dividers, no zebra stripes. Values are mono.
import type { ReactNode } from "react";

/** One column: its header, how to show a row's value, and which side the text sits on. */
export interface Column<Row> {
  key: string;
  header: string;
  // Numeric columns are right-aligned so digits line up.
  align?: "left" | "right";
  // Long text, such as a reason, wraps instead of widening the table.
  wrap?: boolean;
  render: (row: Row) => ReactNode;
}

/**
 * A table of `rows`. With no rows it shows the `empty` line of text instead of a bare grid. When
 * `onSelect` is given, a row can be chosen by click, Enter or Space, and the row whose key is
 * `selectedKey` is marked.
 */
export function DataTable<Row>({
  label,
  columns,
  rows,
  rowKey,
  empty,
  selectedKey,
  onSelect,
}: {
  label: string;
  columns: readonly Column<Row>[];
  rows: readonly Row[];
  rowKey: (row: Row) => string | number;
  empty: string;
  selectedKey?: string | number | null;
  onSelect?: (row: Row) => void;
}) {
  if (rows.length === 0) return <p className="px-3 py-2 text-ink-2">{empty}</p>;
  return (
    // A narrow panel scrolls the table sideways instead of widening the page.
    <div className="overflow-x-auto">
      <table aria-label={label} className="w-full border-collapse font-mono text-left">
        <thead>
          <tr className="text-[11px] leading-4 text-ink-3">
            {columns.map((column) => (
              <th
                key={column.key}
                scope="col"
                className={`h-7 px-3 font-sans font-normal ${column.align === "right" ? "text-right" : ""}`}
              >
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const key = rowKey(row);
            const selected = selectedKey !== undefined && selectedKey === key;
            return (
              <tr
                key={key}
                aria-current={selected ? "true" : undefined}
                tabIndex={onSelect ? 0 : undefined}
                onClick={onSelect ? () => onSelect(row) : undefined}
                onKeyDown={
                  onSelect
                    ? (event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          onSelect(row);
                        }
                      }
                    : undefined
                }
                className={`border-t border-line-faint text-ink-1 outline-none ${
                  onSelect
                    ? "cursor-pointer transition-colors duration-[120ms] hover:bg-raised focus-visible:ring-1 focus-visible:ring-signal-select focus-visible:ring-inset"
                    : ""
                } ${selected ? "bg-raised shadow-[inset_2px_0_0_var(--color-signal-select)]" : ""}`}
              >
                {columns.map((column) => (
                  <td
                    key={column.key}
                    className={`px-3 py-1.5 ${column.wrap ? "min-w-48 whitespace-normal" : "whitespace-nowrap"} ${column.align === "right" ? "text-right" : ""}`}
                  >
                    {column.render(row)}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
