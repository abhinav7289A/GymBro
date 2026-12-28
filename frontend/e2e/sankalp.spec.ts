import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { button, unique } from "./helpers";

test.use({ permissions: ["microphone"] });

async function newcomer(page: Page, request: APIRequestContext) {
  const handle = `asha_${unique()}`;
  const { token } = await (await request.post("/api/account/signup", { data: { email: `${handle}@example.com`, password: "correct horse", lang: "en" } })).json();
  const headers = { Authorization: `Bearer ${token}` };
  await request.put("/api/community/me", { headers, data: { handle, name: "Asha", bio: "" } });
  await request.patch("/api/me", { headers, data: { goal: "stay_fit", gym_days: ["mon", "tue", "wed", "thu", "fri", "sat", "sun"], gym_time: "23:59", diet: "vegan" } });
  await page.addInitScript((t) => localStorage.setItem("gymbro.token", t), token);
  await page.goto("/");
  await page.getByRole("link", { name: "Make my Sankalp" }).click();
}
const words = "I want to play with my daughter without getting tired";

test("a promise is made, and Bro brings it back on a hard day", async ({ page, request }) => {
  await newcomer(page, request);
  await page.getByLabel("Or type it").fill(words);
  await page.screenshot({ path: "test-results/shots/sankalp-1.png", fullPage: true });
  await button(page, "Next").click();
  await button(page, "Tap to speak").click(); // the second answer by voice
  await page.waitForTimeout(1200);
  await button(page, "Stop").click();
  await expect(page.getByLabel("Is this right?")).toHaveValue(/office/);
  await page.screenshot({ path: "test-results/shots/sankalp-2.png", fullPage: true });
  await button(page, "Make this promise").click();
  await expect(page.getByText("If I run out of time, I'll do 10 minutes at home.").last()).toBeVisible();
  await page.screenshot({ path: "test-results/shots/sankalp-3.png", fullPage: true });
  await page.getByRole("link", { name: "Go to Home" }).click();
  await expect(page.locator("blockquote")).toHaveText(words);
  await page.screenshot({ path: "test-results/shots/sankalp-4.png", fullPage: true });
  await page.getByRole("link", { name: "Can't make it today?" }).click();
  await button(page, "No time").click();
  await expect(page.locator(".bubble-text")).toContainText("We planned for a day like this. Your 10 minutes are ready.");
  await expect(page.locator("blockquote")).toHaveText(words);
  await page.waitForTimeout(1900);
  await page.screenshot({ path: "test-results/shots/sankalp-5.png", fullPage: true });
});

test("a harmful promise is not saved, and one can be removed", async ({ page, request }) => {
  await newcomer(page, request);
  await page.getByLabel("Or type it").fill("I will starve to lose weight");
  await button(page, "Next").click();
  await button(page, "Being tired").click();
  await expect(page.locator(".bro--concerned")).toBeVisible();
  await expect(page.locator("blockquote")).toHaveCount(0);
  await button(page, "Change it").click();
  await page.getByLabel("Or type it").fill(words);
  await button(page, "Next").click();
  await button(page, "Being tired").click();
  await expect(page.locator("blockquote")).toHaveText(words);
  await page.goto("/sankalp");
  await button(page, "Remove").click();
  await expect(page.getByText("Question 1 of 2")).toBeVisible();
  await page.goto("/");
  await expect(page.getByRole("link", { name: "Make my Sankalp" })).toBeVisible();
});
