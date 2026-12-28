import { expect, test } from "@playwright/test";
import { button, unique } from "./helpers";

test("skipping today's workout ahead of time, with a tap and no AI", async ({ page, request }) => {
  const handle = `asha_${unique()}`;
  const { token } = await (await request.post("/api/account/signup", {
    data: { email: `${handle}@example.com`, password: "correct horse", lang: "en" } })).json();
  const headers = { Authorization: `Bearer ${token}` };
  await request.put("/api/community/me", { headers, data: { handle, name: "Asha", bio: "" } });
  await request.patch("/api/me", { headers, data: {
    goal: "stay_fit", gym_days: ["mon", "tue", "wed", "thu", "fri", "sat", "sun"], gym_time: "23:59", diet: "vegan" } });
  await page.addInitScript((t) => localStorage.setItem("gymbro.token", t), token);
  await page.goto("/");
  await page.getByRole("link", { name: "Can't make it today?" }).click();
  await expect(page.getByText(/Can't make .* today\?/)).toBeVisible();
  await page.screenshot({ path: "test-results/shots/skip.png", fullPage: true });
  await button(page, "No time").click();
  await expect(page.getByText("New plan")).toBeVisible();
  await expect(page.getByText("10 min, home")).toBeVisible();
  await button(page, /another day/).click();
  await expect(page).toHaveURL(/\/$/, { timeout: 15_000 });
  await expect(page.getByRole("link", { name: "Can't make it today?" })).toHaveCount(0);
});
