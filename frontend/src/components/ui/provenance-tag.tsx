// ProvenanceTag: 11 px text in a 1 px box. Grey for simulated, generated and rule-based; white for real data.

/**
 * Where a record comes from. `rule-based` marks a plan made by the fallback planner, and
 * `template` a report narrative written from fixed wording because the model could not be used.
 */
export type Provenance = "simulated" | "generated" | "rule-based" | "template" | "real";

const TEXT: Record<Exclude<Provenance, "real">, string> = {
  simulated: "Simulated",
  generated: "Generated",
  "rule-based": "Rule-based",
  template: "Template",
};

/** Tag showing a record's provenance. `source` names the origin of real data. */
export function ProvenanceTag({ kind, source }: { kind: Provenance; source?: string }) {
  const text = kind === "real" ? (source ?? "Real") : TEXT[kind];
  return (
    <span
      className={`inline-block rounded-tag border px-1 text-[11px] leading-4 ${
        kind === "real" ? "border-ink-1 text-ink-1" : "border-line-strong text-ink-2"
      }`}
    >
      {text}
    </span>
  );
}
