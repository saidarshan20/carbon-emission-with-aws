import { test, expect } from "@playwright/test";
import path from "node:path";
import fs from "node:fs/promises";

test("local AWS pipeline, saved history, insights and exact export", async ({
  page,
}) => {
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  await expect(page.locator(".practice-banner")).toContainText(
    "Nothing is hosted on AWS",
  );
  await page
    .getByRole("checkbox", { name: /Enable experimental reference preview/ })
    .check();
  await page
    .getByRole("button", { name: "Explore the synthetic sample" })
    .click();
  await expect(page.locator(".quality-row").first()).toContainText("96 / 768", {
    timeout: 30000,
  });
  const runId = await page.locator(".run-metadata>span").first().textContent();
  await page.reload();
  await expect(page.locator(".history-item").first()).toContainText("Ready");
  await page.locator(".history-item").first().click();
  await expect(page.locator(".run-metadata>span").first()).toHaveText(runId);
  await expect(page.locator(".quality-row").first()).toContainText("96 / 768");
  const downloadEvent = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export run JSON" }).click();
  const download = await downloadEvent;
  const report = JSON.parse(await fs.readFile(await download.path(), "utf-8"));
  expect(report.storage.mode).toBe("demo");
  expect(report.storage.factor_version_id).toBeTruthy();
  expect(report.summary.totals.reference_co2_kg).toBe("1192070.7338662571");
  expect(report.summary.totals.approved_co2e_kg).toBeNull();
  await page.screenshot({
    path: "../.tmp/phase2-local-desktop.png",
    fullPage: true,
  });
  await page.getByRole("button", { name: "Run insights", exact: true }).click();
  await expect(page.locator(".insights-explanation")).toContainText(
    "96 of 768 activity records",
  );
  await expect(page.locator(".insights-explanation")).toContainText(
    "Results!M14",
  );
  await expect(page.locator(".assistant-panel")).toContainText(
    "The live AI connection is not enabled.",
  );
  expect(errors).toEqual([]);
});

test("real upload and mobile local practice layout", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page
    .getByLabel("Operational activity CSV")
    .setInputFiles(
      path.resolve(
        "../dataset and other/carbon_ai_synthetic_operational_activity.csv",
      ),
    );
  await page.getByRole("button", { name: "Validate & calculate" }).click();
  await expect(page.locator(".quality-row").first()).toContainText("0 / 768", {
    timeout: 30000,
  });
  await expect(
    page.getByText("Only approved factors were allowed for this run.", {
      exact: false,
    }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: "../.tmp/phase2-local-mobile.png",
    fullPage: true,
  });
});
