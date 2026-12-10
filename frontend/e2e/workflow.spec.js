import { test, expect } from "@playwright/test";
import path from "node:path";
import fs from "node:fs/promises";

test("sample modes, filters, exact export and factor evidence", async ({
  page,
}) => {
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  await expect(
    page
      .locator(".metrics-grid")
      .getByText("Approved CO\u2082", { exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Explore the synthetic sample" })
    .click();
  await expect(
    page.getByText("Only approved factors were allowed for this run.", {
      exact: false,
    }),
  ).toBeVisible();
  await expect(page.locator(".quality-row").first()).toContainText("0 / 768");
  await page
    .getByRole("checkbox", { name: /Enable experimental reference preview/ })
    .check();
  await page
    .getByRole("button", { name: "Explore the synthetic sample" })
    .click();
  await expect(
    page.getByText("Reference preview was enabled for this run.", {
      exact: false,
    }),
  ).toBeVisible();
  await expect(page.locator(".quality-row").first()).toContainText("96 / 768");
  await expect(page.locator(".coverage-number")).toContainText("12.5");
  await page.screenshot({
    path: "../.tmp/carboniq-desktop.png",
    fullPage: true,
  });
  const downloadEvent = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export run JSON" }).click();
  const download = await downloadEvent;
  const report = JSON.parse(await fs.readFile(await download.path(), "utf-8"));
  expect(report.summary.totals.reference_co2_kg).toBe("1192070.7338662571");
  expect(report.summary.totals.approved_co2e_kg).toBeNull();
  expect(
    report.results.filter((r) => r.status === "factor_missing"),
  ).toHaveLength(672);
  expect(
    report.results
      .filter((r) => r.status === "factor_missing")
      .every((r) => r.emissions_kg === null),
  ).toBe(true);
  await page
    .getByLabel("Facility", { exact: true })
    .selectOption("IN-SOL-RAJ-001");
  await page
    .getByLabel("Reporting month", { exact: true })
    .selectOption("2023-04");
  await expect(page.locator(".quality-row").first()).toContainText("1 / 8");
  await page
    .getByLabel("Calculation status")
    .selectOption("calculated_reference");
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await page.getByText("View evidence", { exact: true }).click();
  await expect(page.locator(".evidence")).toContainText("Results!M14");
  await page
    .getByRole("button", { name: "Factor register", exact: true })
    .click();
  await expect(page.locator("tbody tr")).toHaveCount(9);
  expect(errors).toEqual([]);
});

test("real CSV upload connects React to Python", async ({ page }) => {
  await page.goto("/");
  await page
    .getByLabel("Operational activity CSV")
    .setInputFiles(
      path.resolve(
        "../dataset and other/carbon_ai_synthetic_operational_activity.csv",
      ),
    );
  await page.getByRole("button", { name: "Validate & calculate" }).click();
  await expect(
    page.getByText("Only approved factors were allowed for this run.", {
      exact: false,
    }),
  ).toBeVisible();
  await expect(page.locator(".count-pill")).toContainText("768 records");
  await expect(
    page.locator("tbody").getByText("Unknown").first(),
  ).toBeVisible();
});

test("mobile layout and navigation", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page
    .getByRole("checkbox", { name: /Enable experimental reference preview/ })
    .check();
  await page
    .getByRole("button", { name: "Explore the synthetic sample" })
    .click();
  await expect(page.locator(".quality-row").first()).toContainText("96 / 768");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: "../.tmp/carboniq-mobile.png",
    fullPage: true,
  });
  await page
    .getByRole("button", { name: "Activity ledger", exact: true })
    .click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "Every activity. Fully traceable.",
  );
});
