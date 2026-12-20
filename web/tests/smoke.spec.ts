import { existsSync, readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

const FIX = new URL("./fixtures/data/", import.meta.url);
const fixture = (name: string) => readFileSync(new URL(name, FIX), "utf8");
// One kelurahan polygon covering the AOI, so a map click hits it (PMTiles needs byte ranges).
const KEL_TILES = readFileSync(new URL("./fixtures/static/kelurahan.pmtiles", import.meta.url));

async function serve(page: Page, now = "now.json") {
  // Offline: everything except the app and its fixture data is aborted (PMTiles 404 is fine).
  await page.route(/^https?:\/\/(?!localhost:5179\/)/, (route) => route.abort());
  await page.route("**/static/**", (route) => {
    const range = /bytes=(\d+)-(\d+)/.exec(route.request().headers()["range"] ?? "");
    if (!route.request().url().endsWith("/kelurahan.pmtiles") || !range) {
      return route.fulfill({ status: 404, body: "" });
    }
    const start = Number(range[1]);
    const end = Math.min(Number(range[2]), KEL_TILES.length - 1);
    return route.fulfill({
      status: 206,
      headers: { "Content-Range": `bytes ${start}-${end}/${KEL_TILES.length}` },
      body: KEL_TILES.subarray(start, end + 1),
    });
  });
  // Past events ship with the site; tests use the fixture copies (404 for those without one).
  await page.route("**/events/*.json", (route) => {
    const name = new URL(route.request().url()).pathname.split("/").pop() ?? "";
    const file = new URL(`./fixtures/events/${name}`, import.meta.url);
    if (!existsSync(file)) return route.fulfill({ status: 404, body: "" });
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: readFileSync(file),
    });
  });
  await page.route("**/data/**", (route) => {
    const name = new URL(route.request().url()).pathname.split("/").pop() ?? "";
    const file =
      name === "now.json" ? now : name === "satellite.geojson" ? "satellite-empty.geojson" : name;
    return route.fulfill({ status: 200, contentType: "application/json", body: fixture(file) });
  });
}

/** A point where the map canvas itself is on top (overlays and the phone sheet cover parts). */
async function mapPoint(page: Page) {
  return page.evaluate(() => {
    const canvas = document.querySelector(".maplibregl-canvas");
    if (!canvas) throw new Error("no map canvas");
    const r = canvas.getBoundingClientRect();
    for (let fy = 0.5; fy > 0.1; fy -= 0.05) {
      for (const fx of [0.5, 0.7, 0.3, 0.85]) {
        const x = r.left + r.width * fx;
        const y = r.top + r.height * fy;
        if (document.elementFromPoint(x, y)?.classList.contains("maplibregl-canvas")) {
          return { x, y };
        }
      }
    }
    throw new Error("map canvas fully covered");
  });
}

test.beforeEach(async ({ page }) => {
  await serve(page);
});

test("renders map and KPIs", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator(".maplibregl-canvas")).toBeVisible();
  await expect(page.getByTestId("kpi-flagged")).toContainText("2");
  // The last hour's IMERG has not arrived yet: the KPI uses the newest complete 3 h (ending 1 h earlier).
  await expect(page.getByTestId("kpi-rain")).toContainText("55");
  await expect(page.getByTestId("kpi-gauge")).toContainText("Manggarai BKB");
  await expect(page.getByTestId("kpi-satellite")).toContainText("6 jam lalu");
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
  await expect(page.getByTestId("satellite-banner")).toHaveText(
    "Belum ada peta banjir satelit dalam 24 jam",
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

test.describe("critique fixes", () => {
  test("satellite KPI names a pass, not an image", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByTestId("kpi-satellite")).toContainText("Lintasan satelit");
  });

  test("severity badges use their own words and glyph", async ({ page }) => {
    await page.goto("/");
    const badge = page.getByTestId("alert-report:400300").locator(".badge");
    await expect(badge).toHaveText("Berat");
    await expect(badge.locator("svg.sev-bars")).toHaveCount(1);
  });

  test("stale sources are listed first", async ({ page }) => {
    await page.unrouteAll();
    await serve(page, "now-stale.json");
    await page.goto("/");
    await expect(page.locator(".chips > li").first()).toHaveAttribute("data-stale", "true");
  });

  test("history situation shows an absolute time at 375", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await page.goto("/");
    await page.getByRole("tab", { name: "Riwayat" }).click();
    await expect(page.getByTestId("situation")).toContainText("WIB");
    await expect(page.getByTestId("situation")).not.toContainText("lalu");
  });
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

for (const [width, height] of [
  [1440, 900],
  [375, 812],
] as const) {
  test(`kerentanan layer toggles and popover shows four components and the word proksi @${width}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height });
    await page.goto("/");
    await page.getByRole("button", { name: "Kerentanan" }).click();
    const legend = page.getByTestId("vuln-legend");
    await expect(legend).toContainText("relatif");
    // Phones: the legend lives in the bottom sheet, leaving the small map strip clear.
    if (width < 1024)
      await expect(page.getByTestId("sheet").getByTestId("vuln-legend")).toBeVisible();
    await page.screenshot({ path: `test-results/kerentanan-legend-${width}.png` });
    await expect(legend.getByTestId("vuln-note")).toHaveAttribute("title", /bukan risiko/);
    const point = await mapPoint(page);
    const pop = page.locator(".vuln-popover");
    await expect(async () => {
      await page.mouse.click(point.x, point.y);
      await expect(pop).toBeVisible({ timeout: 1000 });
    }).toPass({ timeout: 15000 });
    await page.screenshot({ path: `test-results/kerentanan-${width}.png` });
    await expect(pop.getByTestId("vuln-bar")).toHaveCount(4);
    await expect(pop).toContainText("proksi");
    await expect(pop).toContainText("Uji");
    // Visible on touch screens too, not only in a tooltip; with its data vintage.
    await expect(legend).toContainText("Bukan risiko banjir");
    await expect(legend).toContainText("2025");
    await page.locator(".map-toggle").getByRole("button", { name: "Peta", exact: true }).click();
    await expect(pop).toHaveCount(0);
  });
}

for (const width of [1440, 375]) {
  test(`method tab shows the sar tables at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: width > 1000 ? 900 : 800 });
    await page.goto("/");
    await page.getByRole("tab", { name: "Metode" }).click();
    const method = page.getByTestId("method");
    await expect(method.locator("table").filter({ hasText: "CSI" }).first()).toBeVisible();
    await expect(page.getByTestId("sar-mask")).not.toBeEmpty();
    await expect(page.getByTestId("disclaimer")).toBeVisible();
    await page.screenshot({ path: `test-results/method-${width}.png`, fullPage: true });
    await page.getByRole("tab", { name: "Sekarang" }).click();
    await expect(page.locator(".maplibregl-canvas")).toBeVisible();
  });
}

test.describe("scrubber", () => {
  test("scrubber starts at the latest hour", async ({ page }) => {
    await page.goto("/");
    const slider = page.getByRole("slider");
    await expect(slider).toHaveAttribute("aria-valuenow", "3");
    await expect(slider).toHaveAttribute("aria-valuemax", "3");
    await expect(slider).toHaveAttribute("aria-valuetext", /12\.00 WIB/);
  });

  test("arrow keys step one hour and the KPI updates", async ({ page }) => {
    await page.goto("/");
    const slider = page.getByRole("slider");
    await expect(page.getByTestId("kpi-flagged")).toContainText("2");
    await slider.focus();
    await page.keyboard.press("ArrowLeft");
    await page.keyboard.press("ArrowLeft");
    await expect(slider).toHaveAttribute("aria-valuenow", "1");
    await expect(page.getByTestId("kpi-flagged")).toContainText("1");
    await page.keyboard.press("End");
    await expect(slider).toHaveAttribute("aria-valuenow", "3");
  });

  test("scrub to a missing hour shows no-data", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("slider").focus();
    await page.keyboard.press("ArrowLeft");
    await expect(page.getByTestId("map-nodata")).toContainText("Tidak ada data jam ini");
    await expect(page.getByTestId("kpi-flagged").locator(".kpi-value")).toHaveText(/^—/);
    await page.screenshot({ path: "test-results/scrub-missing-1440.png" });
  });

  test("pass ticks are marked", async ({ page }) => {
    // The fixture's pass is before the window (it feeds pass age); add one inside it.
    await page.route("**/data/timeline.json", (route) => {
      const tl = JSON.parse(fixture("timeline.json")) as { passes: string[] };
      tl.passes.push("2026-01-23T03:20:00Z");
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(tl),
      });
    });
    await page.goto("/");
    await expect(page.getByTestId("pass-tick")).toHaveCount(1);
  });
});

test("right rail shows the area chart and pill tabs", async ({ page }) => {
  await page.goto("/");
  const rail = page.getByTestId("right-rail");
  await expect(rail.getByRole("tab", { name: "Area terdampak" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect(rail.getByTestId("breakdown")).toContainText("Tebet");
  await rail.getByRole("tab", { name: "Hujan / Pos air" }).click();
  await expect(rail.getByTestId("area-chart").locator("canvas").first()).toBeVisible();
  await expect(rail.getByTestId("breakdown")).toHaveCount(0);
  await page.screenshot({ path: "test-results/right-rail-1440.png" });

  const area = page.getByLabel("Kab/kota");
  await expect(area.locator("option")).toHaveText([
    "Semua kab/kota",
    "Kota Adm. Jakarta Pusat",
    "Kota Adm. Jakarta Selatan",
    "Kota Bekasi",
  ]);
  await area.selectOption("Kota Bekasi");
  await expect(page.getByTestId("kpi-flagged").locator(".kpi-value")).toHaveText("0");

  await rail.getByLabel("Sumber").selectOption({ label: "Pos air" });
  await expect(page.getByTestId("alert-report:400300")).toHaveCount(0);
  await expect(page.getByTestId("alert-gauge:manggarai-bkb")).toBeVisible();
});

test.describe("popover", () => {
  test("clicking an alert flies to it and opens its popover", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("alert-report:400300").click();
    const pop = page.getByTestId("popover");
    await expect(pop).toContainText("-6.24130, 106.86520");
    await expect(pop).toContainText("80 cm");
  });

  test("selected feature has a ring marker", async ({ page }) => {
    await page.goto("/");
    await page.getByTestId("alert-report:400300").click();
    await expect(page.getByTestId("ring-marker")).toHaveCount(1);
    await page.getByTestId("alert-gauge:manggarai-bkb").click();
    await expect(page.getByTestId("ring-marker")).toHaveCount(1);
    await expect(page.getByTestId("popover")).toContainText("905 cm");
  });

  test("clicking a kelurahan opens its popover with HAND", async ({ page }) => {
    await page.goto("/");
    await expect(page.locator(".maplibregl-canvas")).toBeVisible();
    const point = await mapPoint(page);
    const pop = page.getByTestId("popover");
    await expect(async () => {
      await page.mouse.click(point.x, point.y);
      await expect(pop).toBeVisible({ timeout: 1000 });
    }).toPass({ timeout: 15000 });
    await expect(pop).toContainText("Tebet Barat");
    await expect(pop).toContainText("Banjir terkonfirmasi");
    await expect(pop).toContainText("HAND");
    await expect(pop).toContainText("1,5 m");
    await expect(pop).toContainText("Laporan warga 6 jam");
    await expect(page.getByTestId("ring-marker")).toHaveCount(1);
    await page.screenshot({ path: "test-results/popover-kelurahan-1440.png" });
  });

  test("Esc closes the popover and returns focus to the card", async ({ page }) => {
    await page.goto("/");
    const card = page.getByTestId("alert-report:400300");
    await card.click();
    await expect(page.getByTestId("popover")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByTestId("popover")).toHaveCount(0);
    await expect(page.getByTestId("ring-marker")).toHaveCount(0);
    await expect(card).toBeFocused();
  });
});

/** Screen point of a lon/lat on the initial view: the map opens fitted to the AOI box. */
async function lonLatPx(page: Page, lon: number, lat: number) {
  const r = await page.locator(".maplibregl-canvas").boundingBox();
  if (!r) throw new Error("no map canvas");
  const mx = (x: number) => (x + 180) / 360;
  const my = (y: number) =>
    (1 - Math.log(Math.tan(Math.PI / 4 + (y * Math.PI) / 360)) / Math.PI) / 2;
  const [w, s, e, n] = [106.3, -6.9, 107.3, -5.9];
  const scale = Math.min(r.width / (mx(e) - mx(w)), r.height / (my(s) - my(n)));
  return {
    x: r.x + r.width / 2 + (mx(lon) - (mx(w) + mx(e)) / 2) * scale,
    y: r.y + r.height / 2 + (my(lat) - (my(s) + my(n)) / 2) * scale,
  };
}

async function drawBox(page: Page, [w, s, e, n]: [number, number, number, number]) {
  await page.getByRole("button", { name: "Gambar area" }).click();
  const a = await lonLatPx(page, w, n);
  const b = await lonLatPx(page, e, s);
  await page.mouse.click(a.x, a.y);
  await page.mouse.move(b.x, b.y, { steps: 5 });
  await page.mouse.click(b.x, b.y);
}

test.describe("aoi", () => {
  test("drawing a box updates the KPIs", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByTestId("kpi-flagged").locator(".kpi-value")).toHaveText("2");
    await page.waitForTimeout(500);
    // Gambir only (status 1): no kelurahan at Indikasi banjir or worse.
    await drawBox(page, [106.8, -6.195, 106.835, -6.16]);
    await expect(page.getByTestId("kpi-flagged").locator(".kpi-value")).toHaveText("0");
    await expect(page.getByTestId("aoi-label")).toContainText("A–D");
    await expect(page.getByTestId("popover")).toHaveCount(0);
    await page.screenshot({ path: "test-results/aoi-box-1440.png" });
  });

  test("a box over the sea shows dashes and the empty state", async ({ page }) => {
    await page.goto("/");
    await page.waitForTimeout(500);
    // No fixture kelurahan there (and clear of the map's buttons).
    await drawBox(page, [107.15, -6.6, 107.25, -6.5]);
    await expect(page.getByTestId("kpi-flagged").locator(".kpi-value")).toHaveText(/^—/);
    await expect(page.getByTestId("kpi-reports").locator(".kpi-value")).toHaveText(/^—/);
    await expect(page.getByTestId("right-rail")).toContainText("Tidak ada kelurahan di area ini");
  });

  test("picking a kabkota filters the kpis", async ({ page }) => {
    await page.goto("/");
    await page.getByLabel("Kab/kota").selectOption("Kota Bekasi");
    await expect(page.getByTestId("kpi-flagged").locator(".kpi-value")).toHaveText("0");
    await page.getByLabel("Kab/kota").selectOption("Kota Adm. Jakarta Selatan");
    await expect(page.getByLabel("Kecamatan").locator("option")).toHaveText([
      "Semua kecamatan",
      "Tebet",
    ]);
    await page.getByLabel("Kecamatan").selectOption("Tebet");
    await expect(page.getByTestId("kpi-flagged").locator(".kpi-value")).toHaveText("2");
    await expect(page.getByTestId("kpi-reports").locator(".kpi-value")).toHaveText("3");
  });

  test("reset returns to all", async ({ page }) => {
    await page.goto("/");
    await page.getByLabel("Kab/kota").selectOption("Kota Bekasi");
    await expect(page.getByTestId("kpi-flagged").locator(".kpi-value")).toHaveText("0");
    await page.getByRole("button", { name: "Seluruh Jabodetabek" }).click();
    await expect(page.getByTestId("kpi-flagged").locator(".kpi-value")).toHaveText("2");
    await expect(page.getByLabel("Kab/kota")).toHaveValue("");
  });
});

test.describe("history", () => {
  test("history lists four events", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("tab", { name: "Riwayat" }).click();
    await expect(page.getByTestId("event-pick").getByRole("button")).toHaveCount(4);
  });

  test("choosing an event loads its timeline and shows its validation row", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("tab", { name: "Riwayat" }).click();
    const first = page.getByRole("button", { name: /Banjir Jabodetabek 1 Jan 2020/ });
    await expect(first).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByTestId("event-validation")).toContainText("0,951");
    await expect(page.getByRole("slider")).toHaveAttribute("aria-valuenow", "3");
    await expect(page.getByTestId("kpi-flagged").locator(".kpi-value")).toHaveText("2");
    await expect(page.locator(".maplibregl-canvas")).toBeVisible();
    await expect(page.getByTestId("disclaimer")).toBeVisible();
    await page.screenshot({ path: "test-results/history-1440.png" });
  });

  test("event file 404 shows an error, not a blank map", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("tab", { name: "Riwayat" }).click();
    await page.getByRole("button", { name: /Banjir Jakarta 20 Feb 2021/ }).click();
    await expect(page.getByTestId("event-error")).toBeVisible();
    await expect(page.locator(".maplibregl-canvas")).toHaveCount(0);
  });
});

test.describe("compare", () => {
  test("compare shows two maps and a swipe handle", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("tab", { name: "Bandingkan" }).click();
    await expect(page.locator(".swipe .maplibregl-canvas")).toHaveCount(2);
    const handle = page.getByRole("slider", { name: "Garis pembanding" });
    await expect(handle).toHaveAttribute("aria-valuenow", "50");
    await handle.focus();
    await page.keyboard.press("ArrowRight");
    await expect(handle).toHaveAttribute("aria-valuenow", "55");
    await expect(page.getByTestId("disclaimer")).toBeVisible();
    await expect(page.getByTestId("chip-rain")).toBeVisible();
    await page.waitForTimeout(1500);
    await page.screenshot({ path: "test-results/compare-1440.png" });
  });

  test("delta row reads +1 for flagged", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("tab", { name: "Bandingkan" }).click();
    // Default A = 24 h before B, clamped to the fixture's first hour; step A to hour 1.
    const a = page.getByRole("slider", { name: "Jam A" });
    await expect(a).toHaveValue("0");
    await a.focus();
    await page.keyboard.press("ArrowRight");
    await expect(page.getByTestId("delta-flagged")).toContainText("+1");
    await expect(page.getByTestId("delta-reports")).toContainText("+2");
    await expect(page.getByTestId("delta-rain")).toContainText("—");
  });
});

const WIDTHS = [
  [375, 812],
  [820, 1180],
  [1440, 900],
] as const;
const TABS = ["Sekarang", "Riwayat", "Bandingkan", "Metode"] as const;

test.describe("layouts", () => {
  for (const [width, height] of WIDTHS) {
    test(`no horizontal overflow, disclaimer and data age visible at ${width}`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height });
      await page.goto("/");
      for (const tab of TABS) {
        await page.getByRole("tab", { name: tab, exact: true }).click();
        await expect(page.getByTestId("disclaimer")).toBeVisible();
        if (tab !== "Metode") {
          await expect(page.locator(".maplibregl-canvas").first()).toBeVisible();
          await expect(page.getByTestId("chip-rain")).toBeVisible();
        }
        await page.waitForTimeout(300);
        await page.screenshot({ path: `test-results/layout-${tab}-${width}.png` });
        const overflow = await page.evaluate(
          () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
        );
        expect(overflow, tab).toBeLessThanOrEqual(0);
      }
    });
  }

  test("bell opens the alert drawer at 820", async ({ page }) => {
    await page.setViewportSize({ width: 820, height: 1180 });
    await page.goto("/");
    const bell = page.getByRole("button", { name: /Peringatan/ });
    await expect(bell).toHaveAttribute("aria-expanded", "false");
    await expect(bell).toContainText("3");
    await expect(page.getByTestId("alert-report:400300")).toBeHidden();
    await bell.click();
    await expect(bell).toHaveAttribute("aria-expanded", "true");
    await expect(page.getByTestId("alert-report:400300")).toBeVisible();
    await page.screenshot({ path: "test-results/drawer-820.png" });
    await page.keyboard.press("Escape");
    await expect(bell).toHaveAttribute("aria-expanded", "false");
    // The right rail is a collapsible bottom panel.
    const panel = page.getByRole("button", { name: /Area & legenda/ });
    await expect(page.getByTestId("right-rail")).toBeVisible();
    await panel.click();
    await expect(page.getByTestId("right-rail")).toBeHidden();
  });

  test("bottom sheet tabs at 375", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await page.goto("/");
    await expect(page.getByTestId("situation")).toContainText("Banjir terkonfirmasi");
    const sheet = page.getByTestId("sheet");
    await expect(sheet.getByTestId("alert-report:400300")).toBeVisible();
    // Data age and the confidence legend stay in the sheet on every tab.
    const legendStays = async () => {
      await expect(sheet.getByTestId("chip-rain")).toHaveCount(1);
      await expect(sheet.locator(".confidence")).toHaveCount(1);
    };
    await legendStays();
    await sheet.getByRole("tab", { name: "Area" }).click();
    await expect(sheet.getByTestId("breakdown")).toBeVisible();
    await legendStays();
    await sheet.getByRole("tab", { name: "Linimasa" }).click();
    await expect(sheet.getByTestId("area-chart")).toBeVisible();
    await legendStays();
    await expect(page.getByRole("slider", { name: "Jam yang ditampilkan" })).toBeVisible();
  });

  test("touch targets ≥ 44 px at 375", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await page.goto("/");
    for (const tab of TABS) {
      await page.getByRole("tab", { name: tab, exact: true }).click();
      await page.waitForTimeout(500);
      const small = await page.evaluate(() =>
        [...document.querySelectorAll("button, [role=tab], [role=slider], select, a")]
          .filter((e) => {
            const r = e.getBoundingClientRect();
            return r.width > 0 && r.height > 0 && (r.width < 44 || r.height < 44);
          })
          .map((e) => {
            const r = e.getBoundingClientRect();
            return `${Math.round(r.width)}x${Math.round(r.height)} ${e.outerHTML.slice(0, 70)}`;
          }),
      );
      expect(small, tab).toEqual([]);
    }
  });
});

test.describe("launch fixes", () => {
  test('phone situation shows the data time, not "0 mnt lalu"', async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await page.goto("/");
    const situation = page.getByTestId("situation");
    await expect(situation).toContainText("WIB");
    await expect(situation).not.toContainText("mnt lalu");
  });

  test("satellite KPI falls back to now.json when the last pass is older than the window", async ({
    page,
  }) => {
    await page.route("**/data/timeline.json", (route) => {
      const tl = JSON.parse(fixture("timeline.json")) as { passes: string[] };
      tl.passes = [];
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(tl),
      });
    });
    await page.route("**/data/now.json", (route) => {
      const now = JSON.parse(fixture("now.json")) as { kpis: Record<string, unknown> };
      now.kpis.satellite_last_acquired_at = "2026-01-13T22:25:00Z";
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(now),
      });
    });
    await page.goto("/");
    await expect(page.getByTestId("kpi-satellite")).toContainText("hari lalu");
  });
});

test("index has link-preview tags", async ({ page }) => {
  await page.goto("/");
  const meta = (sel: string) => page.locator(sel).getAttribute("content");
  expect(await meta('meta[property="og:title"]')).toBe("Cloudbreak Atlas");
  expect(await meta('meta[property="og:image"]')).toBe("https://cloudbreak-atlas.pages.dev/og.png");
  expect(await meta('meta[name="twitter:card"]')).toBe("summary_large_image");
  expect(await meta('meta[name="description"]')).toBeTruthy();
  const og = await page.request.get("/og.png");
  expect(og.status()).toBe(200);
  expect(og.headers()["content-type"]).toBe("image/png");
});
