// CaptureInspector: everything stored about one capture, with a Simulated tag.
"use client";

import { KeyValue } from "@/components/ui/key-value";
import { Panel } from "@/components/ui/panel";
import { ProvenanceTag } from "@/components/ui/provenance-tag";
import { formatConfidence, formatDataSize, readingFacts } from "@/lib/captures";
import { formatLatLon } from "@/lib/globe-entities";
import { formatUtc } from "@/lib/hotspot-entities";
import { formatSimTime } from "@/lib/sim-time";
import type { Observation } from "@/types/mission";

/** Full detail of `capture`, with a control that clears the selection. */
export function CaptureInspector({
  capture,
  onClear,
}: {
  capture: Observation;
  onClear: () => void;
}) {
  return (
    <Panel label="Capture" action={<ProvenanceTag kind="simulated" />}>
      <div className="flex flex-col gap-3 p-3">
        <button
          type="button"
          onClick={onClear}
          className="self-start rounded-control text-ink-2 outline-none hover:text-ink-1 focus-visible:ring-1 focus-visible:ring-signal-select"
        >
          Clear selection
        </button>
        <p className="text-[15px] leading-[22px] font-semibold">
          Capture {capture.id} · {capture.callsign}
        </p>
        <dl>
          <KeyValue label="Mission">{capture.mission_id}</KeyValue>
          <KeyValue label="Asset">{capture.callsign}</KeyValue>
          <KeyValue label="Sensor">{capture.sensor_type}</KeyValue>
          <KeyValue label="Target">Hotspot {capture.hotspot_id}</KeyValue>
          <KeyValue label="Target position">
            {formatLatLon(capture.hotspot_lat, capture.hotspot_lon)}
          </KeyValue>
          <KeyValue label="Captured">{formatSimTime(capture.captured_at_min)}</KeyValue>
          <KeyValue label="Asset position">
            {formatLatLon(capture.footprint_lat, capture.footprint_lon)}
          </KeyValue>
          {readingFacts(capture.sensor_type, capture.reading).map((fact) => (
            <KeyValue key={fact.label} label={fact.label}>
              {fact.value}
            </KeyValue>
          ))}
          <KeyValue label="Confidence">{formatConfidence(capture.confidence)}</KeyValue>
          <KeyValue label="Data size">{formatDataSize(capture.data_size_mb)}</KeyValue>
          <KeyValue label="Source">Simulated</KeyValue>
          <KeyValue label="Recorded">{formatUtc(capture.created_at)}</KeyValue>
        </dl>
      </div>
    </Panel>
  );
}

/** The inspector's line of text when no capture is selected. */
export function NoCaptureSelected() {
  return (
    <Panel label="Capture">
      <p className="px-3 py-2 text-ink-2">Select a capture to see its detail.</p>
    </Panel>
  );
}
