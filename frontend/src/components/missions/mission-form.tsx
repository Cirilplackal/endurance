// MissionForm: an objective, a watched region and a priority; the objective is checked beside its field.
"use client";

import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Panel } from "@/components/ui/panel";
import { Select } from "@/components/ui/select";
import { PRIORITY_LABEL } from "@/lib/missions";
import { WATCHED_REGIONS } from "@/lib/regions";
import type { CreateMissionBody, Priority } from "@/types/mission";

/** Longest objective the backend accepts, in characters. */
const MAX_OBJECTIVE_CHARS = 2000;

const REGION_OPTIONS = WATCHED_REGIONS.map((region) => ({ value: region.name, label: region.name }));
const PRIORITY_OPTIONS = (Object.keys(PRIORITY_LABEL) as Priority[]).map((value) => ({
  value,
  label: PRIORITY_LABEL[value],
}));

/** Returns what is wrong with an objective, or null if it is fine. */
export function objectiveError(objective: string): string | null {
  const trimmed = objective.trim();
  if (trimmed.length === 0) return "Enter an objective, for example: Track the fires near Redding.";
  if (trimmed.length > MAX_OBJECTIVE_CHARS) {
    return `Shorten the objective to ${MAX_OBJECTIVE_CHARS} characters or fewer.`;
  }
  return null;
}

/**
 * The form that starts a mission. `onSubmit` resolves true when the mission was created, which
 * clears the objective. `error` is the last failure from the backend, shown under the button.
 */
export function MissionForm({
  onSubmit,
  busy,
  error,
}: {
  onSubmit: (body: CreateMissionBody) => Promise<boolean>;
  busy: boolean;
  error: string | null;
}) {
  const [objective, setObjective] = useState("");
  const [regionName, setRegionName] = useState(WATCHED_REGIONS[0].name);
  const [priority, setPriority] = useState<Priority>("normal");
  // Errors show after the first submit, so a half-typed objective is not shouted at.
  const [submitted, setSubmitted] = useState(false);

  const problem = objectiveError(objective);
  const showProblem = submitted && problem !== null;

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setSubmitted(true);
    if (problem !== null) return;
    const region = WATCHED_REGIONS.find((r) => r.name === regionName) ?? WATCHED_REGIONS[0];
    const created = await onSubmit({
      objective: objective.trim(),
      region_bbox: region.bbox,
      priority,
    });
    if (created) {
      setObjective("");
      setSubmitted(false);
    }
  }

  return (
    <Panel label="New mission">
      <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-3 p-3">
        <div className="flex flex-col gap-1.5">
          <div className="flex items-baseline justify-between gap-2">
            <label htmlFor="mission-objective" className="text-[11px] leading-4 text-ink-2">
              Objective
            </label>
            {showProblem && (
              <p id="mission-objective-error" role="alert" className="text-right text-[11px] leading-4 text-signal-alert">
                {problem}
              </p>
            )}
          </div>
          <textarea
            id="mission-objective"
            value={objective}
            onChange={(event) => setObjective(event.target.value)}
            rows={3}
            aria-invalid={showProblem}
            aria-describedby={showProblem ? "mission-objective-error" : undefined}
            placeholder="Track the active fire fronts and tell me where they are heading."
            className="resize-none rounded-control border border-line-strong bg-raised px-2 py-1.5 text-ink-1 outline-none placeholder:text-ink-3 focus-visible:ring-1 focus-visible:ring-signal-select aria-[invalid=true]:border-signal-alert"
          />
        </div>

        <div className="flex flex-col gap-1.5">
          <label id="mission-region-label" htmlFor="mission-region" className="text-[11px] leading-4 text-ink-2">
            Region
          </label>
          <Select
            id="mission-region"
            ariaLabelledBy="mission-region-label"
            value={regionName}
            onValueChange={setRegionName}
            options={REGION_OPTIONS}
          />
        </div>

        <div className="flex flex-col gap-1.5">
          <label id="mission-priority-label" htmlFor="mission-priority" className="text-[11px] leading-4 text-ink-2">
            Priority
          </label>
          <Select
            id="mission-priority"
            ariaLabelledBy="mission-priority-label"
            value={priority}
            onValueChange={(value) => setPriority(value as Priority)}
            options={PRIORITY_OPTIONS}
          />
        </div>

        <Button type="submit" disabled={busy}>
          Create mission
        </Button>
        {error && (
          <p role="alert" className="text-[11px] leading-4 text-signal-alert">
            {error}
          </p>
        )}
      </form>
    </Panel>
  );
}
