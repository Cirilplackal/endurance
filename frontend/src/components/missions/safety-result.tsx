// SafetyResult: whether the plan passed the deterministic safety check, and each issue in plain words.
import { StatusMark } from "@/components/ui/status-mark";
import { describeIssue } from "@/lib/missions";
import type { Assignment, SafetyReport } from "@/types/mission";

/** The safety check outcome. A failed check lists every issue, with its assignment and rule. */
export function SafetyResult({
  report,
  assignments,
  asset,
}: {
  report: SafetyReport;
  assignments: readonly Assignment[];
  asset: (satelliteId: number) => string;
}) {
  return (
    <section aria-label="Safety check" className="flex flex-col gap-1.5 border-t border-line px-3 py-2">
      <p>
        <StatusMark tone={report.passed ? "ok" : "alert"}>
          {report.passed ? "Safety check passed" : "Safety check failed"}
        </StatusMark>
      </p>
      {!report.passed && (
        <ul className="flex flex-col gap-1 text-ink-2">
          {report.issues.map((issue, index) => (
            <li key={`${issue.assignment_index}-${issue.code}-${index}`}>
              {describeIssue(issue, asset, (i) => assignments[i]?.satellite_id)}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
