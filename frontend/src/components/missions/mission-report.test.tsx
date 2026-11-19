// Unit tests for the report view: facts as tables, origin tags, skipped reasons and the narrative label.
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { makeMission, makeReport } from "@/lib/mission-factory";
import type { MissionReport } from "@/types/mission";

import { MissionDetail } from "./mission-detail";
import { MissionReportView } from "./mission-report";

function view(report: MissionReport = makeReport()) {
  if (!report.facts) throw new Error("the test report needs facts");
  return render(<MissionReportView facts={report.facts} narrative={report.narrative} />);
}

describe("MissionReportView facts", () => {
  it("states the result from the facts", () => {
    view();

    expect(screen.getByText("2 of 3 planned captures stored; 1 skipped.")).toBeInTheDocument();
  });

  it("lists each target with its detection, captures and combined confidence", () => {
    view();

    const targets = screen.getByRole("table", { name: "Report targets" });
    const row = within(targets).getByText("Hotspot 11137").closest("tr") as HTMLElement;
    expect(within(row).getByText("42.40°N 121.75°W")).toBeInTheDocument();
    expect(within(row).getByText("55%")).toBeInTheDocument();
    expect(within(row).getByText("72%")).toBeInTheDocument();
    expect(within(row).getAllByRole("cell")[3]).toHaveTextContent("2");
  });

  it("lists each satellite used with its captures and skips", () => {
    view();

    const table = screen.getByRole("table", { name: "Report satellites" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((r) => r.textContent)).toEqual([
      expect.stringContaining("PGS-03"),
      expect.stringContaining("ORN-01"),
    ]);
  });

  it("lists a skipped capture with its reason", () => {
    view();

    const table = screen.getByRole("table", { name: "Skipped captures" });
    expect(within(table).getByText("ORN-01 battery is below the limit.")).toBeInTheDocument();
    expect(within(table).getByText("Hotspot 130509")).toBeInTheDocument();
  });

  it("says so in one line when nothing was skipped", () => {
    const report = makeReport();
    view({ ...report, facts: { ...report.facts!, skipped: [], skipped_count: 0 } });

    expect(screen.getByText("No captures were skipped.")).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "Skipped captures" })).not.toBeInTheDocument();
  });

  it("right-aligns the numeric columns", () => {
    view();

    const targets = within(screen.getByRole("table", { name: "Report targets" }));
    expect(targets.getByRole("columnheader", { name: "Captures" })).toHaveClass("text-right");
    expect(targets.getByRole("columnheader", { name: "Confidence" })).toHaveClass("text-right");
  });
});

describe("MissionReportView origin tags", () => {
  it("tags a synthetic target and every satellite and skip as Simulated", () => {
    view();

    const targets = screen.getByRole("table", { name: "Report targets" });
    const synthetic = within(targets).getByText("Hotspot 11137").closest("tr") as HTMLElement;
    expect(within(synthetic).getAllByText("Simulated").length).toBeGreaterThanOrEqual(2);
    const satellites = screen.getByRole("table", { name: "Report satellites" });
    expect(within(satellites).getAllByText("Simulated")).toHaveLength(2);
    const skipped = screen.getByRole("table", { name: "Skipped captures" });
    expect(within(skipped).getAllByText("Simulated")).toHaveLength(1);
  });

  it("tags a FIRMS target as real with its source name", () => {
    view();

    const targets = screen.getByRole("table", { name: "Report targets" });
    const row = within(targets).getByText("Hotspot 130509").closest("tr") as HTMLElement;
    expect(within(row).getAllByText("NASA FIRMS").length).toBeGreaterThanOrEqual(1);
  });
});

describe("MissionReportView narrative", () => {
  it("is tagged Generated when the model wrote it, with the model named", () => {
    view();

    const narrative = screen.getByRole("heading", { name: "Narrative" }).parentElement as HTMLElement;
    expect(within(narrative).getByText("Generated")).toBeInTheDocument();
    expect(screen.getByText("ollama:qwen3:4b")).toBeInTheDocument();
    expect(screen.getByText("Observe hotspot 130509 again.")).toBeInTheDocument();
  });

  it("is labelled a template, with the reason, when the model could not be used", () => {
    const report = makeReport();
    view({
      ...report,
      narrative: {
        summary: "2 of 3 planned captures stored; 1 skipped.",
        follow_ups: [],
        source: "template",
        model: null,
        fallback_reason: "The language model could not be reached: refused",
      },
    });

    expect(screen.getByText("Template")).toBeInTheDocument();
    expect(screen.queryByText("Generated")).not.toBeInTheDocument();
    expect(
      screen.getByText(/Written from a template, not by the model: The language model could not be reached/),
    ).toBeInTheDocument();
  });

  it("is left out when the report has no narrative", () => {
    const report = makeReport();
    render(<MissionReportView facts={report.facts!} />);

    expect(screen.queryByRole("heading", { name: "Narrative" })).not.toBeInTheDocument();
  });
});

describe("MissionDetail with a report", () => {
  const asset = () => "PGS-03";
  const target = () => undefined;

  it("shows the report panel for a report with facts", () => {
    render(
      <MissionDetail
        mission={makeMission({ status: "completed", report: makeReport() })}
        asset={asset}
        target={target}
      />,
    );

    expect(screen.getByRole("region", { name: "Report" })).toBeInTheDocument();
  });

  it("shows a one-line report, and no panel, for a report from before facts existed", () => {
    render(
      <MissionDetail
        mission={makeMission({
          status: "completed",
          report: { summary: "2 of 3 planned captures stored; 1 skipped.", observations: 2 },
        })}
        asset={asset}
        target={target}
      />,
    );

    expect(screen.queryByRole("region", { name: "Report" })).not.toBeInTheDocument();
    expect(screen.getByText("2 of 3 planned captures stored; 1 skipped.")).toBeInTheDocument();
  });
});
