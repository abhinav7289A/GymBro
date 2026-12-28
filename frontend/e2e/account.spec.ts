import { expect, test } from "@playwright/test";
import { button, fakeGoogle, fillProfile, signUp, unique } from "./helpers";

test("sign up, answer the questions, sign out and back in", async ({ page }) => {
  const [email, handle] = [`${unique()}@example.com`, `asha_${unique()}`];
  await fakeGoogle(page);
  await page.goto("/");
  await page.getByRole("link", { name: "Get started" }).click();
  await button(page, "Create account").click();
  await expect(page.getByRole("alert")).toContainText("full email");
  await signUp(page, email);

  await expect(page.getByText("Step 1 of 7")).toBeVisible();
  await button(page, "Next").click();
  await expect(page.getByRole("alert")).toContainText("username");
  await fillProfile(page, "riya_lifts", "Asha"); // a sample person has it
  await expect(page.getByText("That username is taken.")).toBeVisible();
  await expect(page.getByText("riya_lifts is already taken.")).toBeVisible();
  const ideas = page.getByRole("group", { name: "Free usernames" }).getByRole("button");
  await expect(ideas).toHaveCount(3);
  await page.screenshot({ path: "test-results/shots/username.png" });
  const idea = await ideas.first().innerText();
  await ideas.first().click();
  await expect(page.getByLabel("Username")).toHaveValue(idea);
  await expect(page.getByText(`${idea} is available`)).toBeVisible();
  await expect(page.getByText("That username is taken.")).toHaveCount(0);
  await fillProfile(page, handle, "Asha");
  await button(page, "Get stronger").click();
  await expect(button(page, "Next")).toBeDisabled();
  await button(page, "Monday").click();
  await button(page, "Next").click();
  await expect(page.getByText("Step 4 of 7")).toBeVisible();
  await page.reload();
  await expect(page.getByText("Step 4 of 7")).toBeVisible();
  await button(page, "Next").click();
  await button(page, "Vegan").click();
  await page.getByLabel("Age").fill("30");
  await button(page, "Female").click();
  await page.getByLabel("Height").fill("160");
  await page.getByLabel("Weight").fill("60");
  await button(page, "Next").click();
  await expect(page.locator('[aria-pressed="true"]')).toHaveCount(0); // all private at first
  await button(page, "Height").click();
  await expect(button(page, "Height")).toHaveAttribute("aria-pressed", "true");
  await button(page, "Finish").click();
  await expect(page.getByRole("heading", { name: /Asha/ })).toBeVisible();

  await page.goto(`/community/${handle}`);
  await expect(page.locator(".details")).toContainText("160");
  await expect(page.locator(".details dd")).toHaveCount(1);

  await page.goto("/settings");
  await expect(page.getByText(email)).toBeVisible();
  await button(page, "Sign out").click();
  await page.getByRole("link", { name: "I already have an account" }).click();
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("wrong password");
  await button(page, "Sign in").click();
  await expect(page.getByRole("alert")).toContainText("don't match");
  await expect(page).toHaveURL(/account/);
  await page.getByLabel("Password", { exact: true }).fill("correct horse");
  await button(page, "Sign in").click();
  await expect(page.getByRole("heading", { name: /Asha/ })).toBeVisible();
});

test("Google signs up with the name filled in, and signs in the next time", async ({ page }) => {
  const who = unique();
  await fakeGoogle(page, who);
  await page.goto("/account");
  await button(page, "Continue with Google").click();
  await expect(page.getByLabel("Name", { exact: true })).toHaveValue("Gita");
  await fillProfile(page, `gita_${who}`, "Gita");
  await expect(page.getByText("Step 2 of 7")).toBeVisible();
  await page.evaluate(() => localStorage.clear());
  await page.goto("/account?mode=signin");
  await button(page, "Continue with Google").click();
  await expect(page.getByText("Step 2 of 7")).toBeVisible();
});

test("email still works when Google can't load", async ({ page }) => {
  await page.goto("/welcome");
  await page.route("https://accounts.google.com/**", (r) => r.abort());
  await page.goto("/account");
  await page.getByLabel("Email").fill(`${unique()}@example.com`);
  await page.getByLabel("Password", { exact: true }).fill("correct horse");
  await button(page, "Create account").click();
  await expect(page.getByText("Step 1 of 7")).toBeVisible();
});
