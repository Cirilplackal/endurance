// PlanTable: the plan as a table. Asset, target and pass start are mono; the reason is plain text.
import { formatSimTime } from "@/lib/sim-time";
import type { Assignment } from "@/types/mission";

/**
 * One row per assignment. `asset` gives a satellite ID's callsign and `target` gives a hotspot
 * ID's position as text, or undefined if that hotspot is not loaded.
 */
export function PlanTable({
  assignments,
  asset,
  target,
}: {
  assignments: readonly Assignment[];
  asset: (satelliteId: number) => string;
  target: (hotspotId: number) => string | undefined;
}) {
  if (assignments.length === 0) {
    return <p className="px-3 py-2 text-ink-2">The plan has no assignments.</p>;
  }
  return (
    <table className="w-full border-collapse text-left">
      <thead>
        <tr className="text-[11px] leading-4 text-ink-3">
          <th scope="col" className="h-7 px-3 font-normal">#</th>
          <th scope="col" className="h-7 px-3 font-normal">Asset</th>
          <th scope="col" className="h-7 px-3 font-normal">Target</th>
          <th scope="col" className="h-7 px-3 font-normal">Pass start</th>
          <th scope="col" className="h-7 px-3 font-normal">Reason</th>
        </tr>
      </thead>
      <tbody>
        {assignments.map((assignment, index) => (
          <tr
            // The same satellite can observe the same fire in one pass of the same plan.
            key={`${assignment.satellite_id}-${assignment.hotspot_id}-${index}`}
            className="border-t border-line-faint align-top"
          >
            <td className="px-3 py-1.5 font-mono text-ink-2">{index + 1}</td>
            <td className="px-3 py-1.5 font-mono whitespace-nowrap text-ink-1">
              {asset(assignment.satellite_id)}
            </td>
            <td className="px-3 py-1.5 font-mono whitespace-nowrap text-ink-1">
              <span className="block">Hotspot {assignment.hotspot_id}</span>
              {target(assignment.hotspot_id) && (
                <span className="block text-[11px] leading-4 text-ink-2">
                  {target(assignment.hotspot_id)}
                </span>
              )}
            </td>
            <td className="px-3 py-1.5 font-mono whitespace-nowrap text-ink-1">
              {formatSimTime(assignment.start_min)}
            </td>
            <td className="px-3 py-1.5 text-ink-2">{assignment.reason}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
