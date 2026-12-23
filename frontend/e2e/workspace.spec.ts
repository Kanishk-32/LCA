import { expect, test } from "@playwright/test";

/**
 * The path a new user takes: open the workspace on a template, calculate, read
 * the result, export the project, and open the exported file again.
 *
 * It runs against the real API and the real static app, so a broken build, a
 * broken route or a broken export all fail here. The selectors are the ones the
 * existing headless browser test in tests/test_ui_browser.py relies on.
 */

declare global {
  interface Window {
    __ECOLENS_READY__?: boolean;
  }
}

test("load a template, calculate, read the result, export and re-import it", async ({ page }) => {
  const apiErrors: string[] = [];
  page.on("response", (response) => {
    if (response.url().includes("/api/") && response.status() >= 500) {
      apiErrors.push(`${response.status()} ${response.url()}`);
    }
  });

  await page.goto("/app.html?template=granular_urea_boundaries");

  // The app signals readiness once the API library and the diagram are in place.
  await page.waitForFunction(() => window.__ECOLENS_READY__ === true);
  // Regular nodes live in #canvas-nodes-layer; system boundary frames live in #canvas-boundaries-layer.
  const nodes = page.locator("#canvas-nodes-layer .flow-node");
  const boundaries = page.locator("#canvas-boundaries-layer .flow-node");
  await expect(nodes).not.toHaveCount(0);
  const nodeCount = await nodes.count();
  const boundaryCount = await boundaries.count();
  expect(nodeCount).toBeGreaterThan(0);
  await expect(page.locator("#project-name-input")).not.toHaveValue("Untitled LCA Project");

  // Calculate: the results view replaces the canvas and reports a total.
  await page.click("#btn-calculate");
  const overlay = page.locator("#results-overlay");
  await expect(overlay).not.toHaveClass(/hidden/);
  await expect(overlay).toContainText("Total Result:");

  const text = await overlay.innerText();
  const match = text.match(/Total Result:\s*([\d.,]+)/);
  expect(match, `no total result in: ${text.slice(0, 200)}`).not.toBeNull();
  const total = Number((match as RegExpMatchArray)[1].replace(/,/g, ""));
  expect(Number.isFinite(total)).toBe(true);
  expect(total).toBeGreaterThan(0);

  // A screening banner appears when any exchange rests on an assumption; when it
  // is shown it must name the count and say what that means.
  const screening = page.locator("#screening-grade-banner");
  if ((await screening.count()) > 0) {
    await expect(screening).toContainText("Screening-grade result");
    await expect(screening).toContainText("of");
  }

  // Export the project as JSON from the overflow menu.
  await page.click("#btn-more-menu");
  const downloadPromise = page.waitForEvent("download");
  await page.click("#menu-export-json");
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/\.json$/);

  const stream = await download.createReadStream();
  const chunks: Buffer[] = [];
  for await (const chunk of stream) chunks.push(chunk as Buffer);
  const exportedText = Buffer.concat(chunks).toString("utf8");
  const exported = JSON.parse(exportedText);

  expect(Array.isArray(exported.nodes)).toBe(true);
  expect(exported.nodes.length).toBe(nodeCount + boundaryCount);
  expect(exported.edges.length).toBeGreaterThan(0);
  expect(exported.project.functional_unit.unit).toBeTruthy();
  expect(exported.schema_version).toBeGreaterThanOrEqual(1);

  // Open the exported file again: the diagram must come back intact.
  await page.setInputFiles("#workspace-file-input", {
    name: "exported-project.json",
    mimeType: "application/json",
    buffer: Buffer.from(exportedText, "utf8"),
  });
  // Match by text rather than .first(): the earlier "Exported ..." toast may still be visible.
  await expect(page.locator("#toast-container .toast", { hasText: /Project imported/i })).toBeVisible();
  await expect(page.locator("#canvas-nodes-layer .flow-node")).toHaveCount(nodeCount);
  await expect(page.locator("#canvas-boundaries-layer .flow-node")).toHaveCount(boundaryCount);

  expect(apiErrors).toEqual([]);
});
