import { expect, test } from "@playwright/test";
import { fakeGoogle } from "./helpers";

// Every screen in every language at 320px and on a laptop: nothing may overflow sideways.
test.setTimeout(50_000); // about 15 screens each
const ROUTES = ["/", "/food", "/learn", "/learn?tab=exercises", "/progress", "/settings", "/sankalp", "/community", "/community?tab=people", "/community/riya_lifts", "/community/post/sample-riya-1"];

for (const lang of ["en", "hi", "bn"]) {
  for (const [name, width, height] of [["phone", 320, 640], ["laptop", 1440, 900]] as const) {
    test(`${lang} on ${name} fits`, async ({ page, request }) => {
      await page.setViewportSize({ width, height });
      const errors: string[] = [];
      page.on("pageerror", (e) => errors.push(e.message));
      const { token } = await (await request.post("/api/session", { data: { lang, demo: true } })).json();
      const headers = { Authorization: `Bearer ${token}` };
      const home = await (await request.get("/api/home", { headers })).json();
      await page.addInitScript((l) => localStorage.setItem("gymbro.lang", l), lang);
      await page.goto("/welcome");
      const fits = async (route: string) => {
        await page.waitForLoadState("networkidle");
        const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        expect(over, route).toBeLessThanOrEqual(0);
        await page.screenshot({ path: `test-results/shots/${lang}-${name}-${route.replace(/\W+/g, "_")}.png`, fullPage: true });
      };
      await fits("welcome");
      await fakeGoogle(page);
      await page.goto("/account");
      await fits("account");
      await page.evaluate((t) => localStorage.setItem("gymbro.token", t), token);
      const upcoming = home.missed.workout_id;
      for (const route of [...ROUTES, `/coach/${upcoming}`]) {
        await page.goto(route);
        await expect(page.locator("main")).toBeVisible();
        await fits(route.startsWith("/coach") ? "coach" : route || "home");
      }
      await page.locator("button.btn--ghost").click();
      await page.locator("textarea").fill("no time");
      await page.locator("button.btn--primary").click();
      await expect(page.locator(".plan-new")).toBeVisible();
      await page.waitForTimeout(1800);
      await fits("coach-plan");
      await page.locator("button.btn--primary").click();
      await expect(page).toHaveURL(/\/workout\//, { timeout: 15_000 });
      await fits("workout");
      expect(errors).toEqual([]);
    });
  }
}

test("dark mode follows the system", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto("/");
  await page.getByRole("button", { name: "Try the demo" }).click();
  await expect(page.locator(".macro").first()).toBeVisible();
  await expect(page.locator("body")).toHaveCSS("background-color", "rgb(17, 19, 23)");
  await page.screenshot({ path: "test-results/shots/dark-phone-home.png" });
});
