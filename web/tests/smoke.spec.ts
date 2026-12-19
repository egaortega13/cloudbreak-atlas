import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

const FIX = new URL("./fixtures/data/", import.meta.url);
const fixture = (name: string) => readFileSync(new URL(name, FIX), "utf8");

async function serve(page: Page, now = "now.json") {
  // Offline: everything except the app and its fixture data is aborted (PMTiles 404 is fine).
  await page.route(/^https?:\/\/(?!localhost:5179\/)/, (route) => route.abort());
  await page.route("**/static/**", (route) => route.fulfill({ status: 404, body: "" }));
  await page.route("**/data/**", (route) => {
    const name = new URL(route.request().url()).pathname.split("/").pop() ?? "";
    const file =
      name === "now.json" ? now : name === "satellite.geojson" ? "satellite-empty.geojson" : name;
    return route.fulfill({ status: 200, contentType: "application/json", body: fixture(file) });
  });
}

test.beforeEach(async ({ page }) => {
  await serve(page);
});

test("renders map and KPIs", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator(".maplibregl-canvas")).toBeVisible();
  await expect(page.getByTestId("kpi-flagged")).toContainText("2");
  await expect(page.getByTestId("kpi-rain")).toContainText("41,5");
  await expect(page.getByTestId("kpi-gauge")).toContainText("Manggarai BKB");
  await expect(page.getByTestId("kpi-satellite")).toContainText("—");
});

test("map worker loads in the built app", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text());
  });
  await page.goto("/");
  await expect(page.locator(".maplibregl-canvas")).toBeVisible();
  await page.waitForTimeout(1500);
  expect(errors.filter((e) => /worker/i.test(e))).toEqual([]);
});

test("defaults to Bahasa Indonesia and toggles", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("disclaimer")).toContainText("Bukan peringatan resmi");
  await page.getByRole("button", { name: "English" }).click();
  await expect(page.getByTestId("disclaimer")).toContainText("Not an official warning");
  await page.reload();
  await expect(page.getByTestId("disclaimer")).toContainText("Not an official warning");
});

test("shows no-satellite banner", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("satellite-banner")).toContainText(
    "Tidak ada citra satelit baru dalam 24 jam",
  );
});

test("stale chip", async ({ page }) => {
  await page.unrouteAll();
  await serve(page, "now-stale.json");
  await page.goto("/");
  const chip = page.getByTestId("chip-rain");
  await expect(chip).toHaveAttribute("data-stale", "true");
  await expect(chip).toContainText("basi");
  await expect(page.getByTestId("chip-bpbd_gauges")).toHaveAttribute("data-stale", "false");
});

test("alert click focuses map", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("alert-report:400300").click();
  await expect(page.locator(".map-popover")).toBeVisible();
  await expect(page.locator(".map-popover")).toContainText("80 cm");
  await expect(page.locator(".focus-ring")).toBeVisible();
});

test("mobile 375px", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/");
  await expect(page.getByTestId("alert-sheet")).toBeVisible();
  await expect(page.getByTestId("disclaimer")).toBeVisible();
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
});
