// The Phase 1 flow in the browser: create a mission, approve the plan, see captures and the report.
// Needs the stack running with LLM_PROVIDER=fake, so the plan is deterministic and offline.
import { expect, test } from "@playwright/test";

const OBJECTIVE = `Find the active fires and image the smoke (${Date.now()}).`;

test("an operator creates a mission, approves it and sees captures and the report", async ({ page }) => {
  await page.goto("/missions");

  // 1. Create: the default region is Northern California.
  await page.getByLabel("Objective").fill(OBJECTIVE);
  await page.getByRole("button", { name: "Create mission" }).click();

  // 2. Plan: the agents finish planning and the approval bar appears.
  const detail = page.getByRole("region", { name: "Mission detail" });
  await expect(detail.getByRole("heading", { name: OBJECTIVE })).toBeVisible();
  const approve = page.getByRole("button", { name: "Approve plan" });
  await expect(approve).toBeEnabled();

  // 3. Approve: execution stores captures, and the report follows.
  await approve.click();
  await expect(page.getByRole("table", { name: "Captures" }).getByRole("row").nth(1)).toBeVisible();
  await expect(page.getByRole("table", { name: "Report targets" })).toBeVisible();

  // 4. Provenance: captures are labelled simulated.
  await expect(page.getByText("Simulated").first()).toBeVisible();
});
