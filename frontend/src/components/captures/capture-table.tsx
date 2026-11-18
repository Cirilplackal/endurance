// CaptureTable: every capture of the open mission in time order, with its reading and source.
"use client";

import { Panel } from "@/components/ui/panel";
import { type Column, DataTable } from "@/components/ui/data-table";
import { formatConfidence, formatReading } from "@/lib/captures";
import { formatSimTime } from "@/lib/sim-time";
import type { Observation } from "@/types/mission";

/** Time without the `SIM ` prefix: every row is sim time, and the column header says so. */
function captureTime(capture: Observation): string {
  return formatSimTime(capture.captured_at_min).slice("SIM ".length);
}

const COLUMNS: readonly Column<Observation>[] = [
  { key: "time", header: "Time (sim)", render: captureTime },
  { key: "asset", header: "Asset", render: (c) => c.callsign },
  { key: "target", header: "Target", render: (c) => `Hotspot ${c.hotspot_id}` },
  { key: "reading", header: "Reading", render: (c) => formatReading(c.sensor_type, c.reading) },
  { key: "confidence", header: "Confidence", align: "right", render: (c) => formatConfidence(c.confidence) },
  { key: "source", header: "Source", render: () => "Simulated" },
];

/**
 * The captures as a table. Choosing a row calls `onSelect` with its ID; the row of `selectedId`
 * is marked. Before the mission executes there is one line of text instead of a grid.
 */
export function CaptureTable({
  captures,
  selectedId,
  onSelect,
}: {
  captures: readonly Observation[];
  selectedId: number | null;
  onSelect: (id: number) => void;
}) {
  return (
    <Panel label="Captures">
      <DataTable
        label="Captures"
        columns={COLUMNS}
        rows={captures}
        rowKey={(capture) => capture.id}
        empty="No captures yet. They appear here when the mission executes."
        selectedKey={selectedId}
        onSelect={(capture) => onSelect(capture.id)}
      />
    </Panel>
  );
}
