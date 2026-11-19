// MissionReport: the facts of a finished mission as tables, then the narrative, each item labelled by origin.
import { Panel } from "@/components/ui/panel";
import { type Column, DataTable } from "@/components/ui/data-table";
import { ProvenanceTag } from "@/components/ui/provenance-tag";
import { formatConfidence } from "@/lib/captures";
import { formatLatLon } from "@/lib/globe-entities";
import { formatSimTime } from "@/lib/sim-time";
import type {
  Provenance,
  ReportFacts,
  ReportNarrative,
  SatelliteFact,
  SkippedFact,
  TargetFact,
} from "@/types/mission";

/** The tag for a figure: real data names its source, simulated and generated data say so. */
function Origin({ provenance, source }: { provenance: Provenance; source?: string }) {
  return provenance === "real" ? (
    <ProvenanceTag kind="real" source={source} />
  ) : (
    <ProvenanceTag kind={provenance} />
  );
}

/** Real hotspots come from NASA FIRMS; the only other source is the synthetic set. */
function targetSource(target: TargetFact): string {
  return target.source === "firms" ? "NASA FIRMS" : "Simulated";
}

const TARGET_COLUMNS: readonly Column<TargetFact>[] = [
  { key: "target", header: "Target", render: (t) => `Hotspot ${t.hotspot_id}` },
  { key: "position", header: "Position", render: (t) => formatLatLon(t.lat, t.lon) },
  { key: "detection", header: "Detection", align: "right", render: (t) => formatConfidence(t.detection_confidence) },
  { key: "captures", header: "Captures", align: "right", render: (t) => t.captures },
  {
    key: "confidence",
    header: "Confidence",
    align: "right",
    render: (t) => (
      <span className="inline-flex items-center gap-2">
        {formatConfidence(t.confidence)}
        <Origin provenance={t.confidence_provenance} source={targetSource(t)} />
      </span>
    ),
  },
  {
    key: "source",
    header: "Source",
    render: (t) => <Origin provenance={t.provenance} source={targetSource(t)} />,
  },
];

const SATELLITE_COLUMNS: readonly Column<SatelliteFact>[] = [
  { key: "asset", header: "Asset", render: (s) => s.callsign },
  { key: "sensor", header: "Sensor", render: (s) => s.sensor_type },
  { key: "captures", header: "Captures", align: "right", render: (s) => s.captures },
  { key: "skipped", header: "Skipped", align: "right", render: (s) => s.skipped },
  { key: "origin", header: "Source", render: (s) => <Origin provenance={s.provenance} /> },
];

const SKIPPED_COLUMNS: readonly Column<SkippedFact>[] = [
  { key: "asset", header: "Asset", render: (k) => k.callsign },
  { key: "target", header: "Target", render: (k) => `Hotspot ${k.hotspot_id}` },
  { key: "planned", header: "Planned for", render: (k) => formatSimTime(k.start_min) },
  { key: "reason", header: "Reason", wrap: true, render: (k) => k.reason },
  { key: "origin", header: "Source", render: (k) => <Origin provenance={k.provenance} /> },
];

/** A small heading for one table of the report. */
function Heading({ children }: { children: string }) {
  return <h3 className="px-3 pt-3 pb-1 text-[11px] leading-4 text-ink-2">{children}</h3>;
}

/** The narrative block: the words, who wrote them, and why a template was used if one was. */
function Narrative({ narrative }: { narrative: ReportNarrative }) {
  const generated = narrative.source === "llm";
  return (
    <div className="flex flex-col gap-2 border-t border-line px-3 py-3">
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-[11px] leading-4 text-ink-2">Narrative</h3>
        <ProvenanceTag kind={generated ? "generated" : "template"} />
      </div>
      <p className="text-ink-1">{narrative.summary}</p>
      {narrative.follow_ups.length > 0 && (
        <>
          <h4 className="text-[11px] leading-4 text-ink-2">Suggested follow-ups</h4>
          <ul className="flex flex-col gap-1 text-ink-1">
            {narrative.follow_ups.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </>
      )}
      {!generated && narrative.fallback_reason && (
        <p className="text-[11px] leading-4 text-ink-2">
          Written from a template, not by the model: {narrative.fallback_reason}
        </p>
      )}
      {generated && narrative.model && (
        <p className="font-mono text-[11px] leading-4 text-ink-2">{narrative.model}</p>
      )}
    </div>
  );
}

/**
 * The report of a finished mission. Every figure is in the facts tables, which are built from stored
 * data; the narrative below them only words those figures.
 */
export function MissionReportView({
  facts,
  narrative,
}: {
  facts: ReportFacts;
  narrative?: ReportNarrative;
}) {
  return (
    <Panel label="Report">
      <p className="px-3 py-2 font-mono text-ink-1">
        {facts.captured} of {facts.planned} planned captures stored; {facts.skipped_count} skipped.
      </p>

      <Heading>Targets</Heading>
      <DataTable
        label="Report targets"
        columns={TARGET_COLUMNS}
        rows={facts.targets}
        rowKey={(t) => t.hotspot_id}
        empty="The plan had no targets."
      />

      <Heading>Satellites used</Heading>
      <DataTable
        label="Report satellites"
        columns={SATELLITE_COLUMNS}
        rows={facts.satellites}
        rowKey={(s) => s.satellite_id}
        empty="No satellite was used."
      />

      <Heading>Skipped captures</Heading>
      <DataTable
        label="Skipped captures"
        columns={SKIPPED_COLUMNS}
        rows={facts.skipped}
        rowKey={(k) => `${k.satellite_id}-${k.hotspot_id}-${k.start_min}`}
        empty="No captures were skipped."
      />

      {narrative && <Narrative narrative={narrative} />}
    </Panel>
  );
}
