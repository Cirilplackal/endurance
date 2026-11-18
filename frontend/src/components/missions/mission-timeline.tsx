// MissionTimeline: one line per mission event, in the order they happened, with a mono timestamp.
import { Panel } from "@/components/ui/panel";
import { describeEvent, eventKey, formatEventTime } from "@/lib/mission-events";
import type { MissionEvent } from "@/types/mission";

/** The events of the open mission. Before any arrives it says so in one line. */
export function MissionTimeline({ events }: { events: readonly MissionEvent[] }) {
  return (
    <Panel label="Timeline">
      {events.length === 0 ? (
        <p className="px-3 py-2 text-ink-2">No events yet.</p>
      ) : (
        <ol>
          {events.map((event) => (
            <li
              key={eventKey(event)}
              className="flex gap-3 border-t border-line-faint px-3 py-1.5 first:border-t-0"
            >
              <time dateTime={event.at} className="shrink-0 font-mono text-ink-2">
                {formatEventTime(event.at)}
              </time>
              <span className="text-ink-1">{describeEvent(event)}</span>
            </li>
          ))}
        </ol>
      )}
    </Panel>
  );
}
