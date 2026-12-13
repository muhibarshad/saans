import { expect, test } from "@playwright/test";

const now = new Date();
now.setUTCMinutes(0, 0, 0);
const iso = (h: number) => new Date(now.getTime() + h * 3600_000).toISOString();

// The API is mocked so the smoke test runs without a backend.
test.beforeEach(async ({ page }) => {
  await page.route("http://api.test/**", async (route) => {
    const url = new URL(route.request().url());
    const json = (body: unknown) => route.fulfill({ json: body });
    if (url.pathname === "/v1/cities")
      return json([{ slug: "lahore", name: "Lahore", lat: 31.52, lon: 74.36, timezone: "Asia/Karachi", has_forecast: true }]);
    if (url.pathname.endsWith("/current"))
      return json({ city: "lahore", pm25: 182, aqi: 245, category: "Very Unhealthy", observed_at: iso(-1), source: "OpenAQ", n_sensors: 12 });
    if (url.pathname.endsWith("/forecast"))
      return json({
        city: "lahore",
        issue_time: iso(0),
        model_version: "v-test",
        hours: Array.from({ length: 48 }, (_, i) => ({ ts: iso(i), horizon: i + 1, pm25: 150 + 30 * Math.sin(i / 4), p10: 120, p90: 200, aqi: 220, category: "Very Unhealthy" })),
      });
    if (url.pathname === "/v1/guidance")
      return json({ category: "Very Unhealthy", language: "en", groups: { general: "Stay indoors with windows closed.", children_elderly: "Kids stay in.", asthma_heart: "Keep medicines close.", outdoor_workers: "Use N95.", schools: "Indoors." }, disclaimer: "Not medical advice." });
    return route.fulfill({ status: 404, json: { error: { code: "not_found", message: "x" } } });
  });
});

test("home page shows the current AQI, advice and forecast", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByLabel("AQI 245")).toBeVisible();
  await expect(page.getByText("Very Unhealthy").first()).toBeVisible();
  await expect(page.getByText("Stay indoors with windows closed.")).toBeVisible();
  await expect(page.getByRole("img", { name: /Forecast chart/ })).toBeVisible();
  await expect(page.getByText("Best time to go out today")).toBeVisible();
});

test("switching to Urdu flips the layout to RTL", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Switch to Urdu" }).click();
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  await expect(page.locator("html")).toHaveAttribute("lang", "ur");
});
