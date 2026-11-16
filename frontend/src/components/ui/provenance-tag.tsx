// ProvenanceTag: 11 px text in a 1 px box. Grey for simulated and generated, white for real data.

/** Where a record comes from. */
export type Provenance = "simulated" | "generated" | "real";

/** Tag showing a record's provenance. `source` names the origin of real data. */
export function ProvenanceTag({ kind, source }: { kind: Provenance; source?: string }) {
  const text = kind === "real" ? (source ?? "Real") : kind === "simulated" ? "Simulated" : "Generated";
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
