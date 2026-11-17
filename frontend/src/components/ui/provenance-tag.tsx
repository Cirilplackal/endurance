// ProvenanceTag: 11 px text in a 1 px box. Grey for simulated, generated and rule-based; white for real data.

/** Where a record comes from. `rule-based` marks a plan made by the fallback planner, not the model. */
export type Provenance = "simulated" | "generated" | "rule-based" | "real";

const TEXT: Record<Exclude<Provenance, "real">, string> = {
  simulated: "Simulated",
  generated: "Generated",
  "rule-based": "Rule-based",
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
