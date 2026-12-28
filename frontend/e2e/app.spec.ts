import { expect, test, type Page } from "@playwright/test";

const mic = { permissions: ["microphone"] };
const button = (page: Page, name: string | RegExp) => page.getByRole("button", { name });

async function demo(page: Page) {
  await page.goto("/");
  await button(page, "Try the demo").click();
  await expect(page.getByText("Sample data")).toBeVisible();
}
async function coach(page: Page) {
  await demo(page);
  await page.getByRole("link", { name: "Talk to Bro" }).click();
  await expect(button(page, "Tap to speak")).toBeVisible();
}
async function type(page: Page, words: string) {
  await button(page, "Type instead").click();
  await page.getByLabel("Your words").fill(words);
  await button(page, "Send").click();
}

test.describe("with a microphone", () => {
  test.use(mic);

  test("demo by voice: Home, Coach, new plan, workout", async ({ page }) => {
    await coach(page);
    await button(page, "Tap to speak").click();
    await expect(page.getByText("Listening")).toBeVisible();
    await page.waitForTimeout(1500);
    await button(page, "Stop").click();
    await expect(page.getByLabel("Is this right?")).toHaveValue(/office/);
    await button(page, "Send").click();
    await expect(page.getByText("New plan")).toBeVisible();
    await expect(page.getByText("10 min, home")).toBeVisible();
    await button(page, /start/i).click();
    await expect(page).toHaveURL(/\/workout\//, { timeout: 15_000 });
    await expect(button(page, "Log set 1")).toBeVisible();
  });

  test("cancelling a recording goes back to asking", async ({ page }) => {
    await coach(page);
    await button(page, "Tap to speak").click();
    await button(page, "Cancel").click();
    await expect(button(page, "Tap to speak")).toBeEnabled();
  });

  test("the centre microphone opens Food and listens", async ({ page }) => {
    await demo(page);
    await button(page, "Speak to log food").click();
    await expect(page.getByText("Listening")).toBeVisible();
    await expect(page).toHaveURL(/\/food$/);
    await page.waitForTimeout(1000);
    await button(page, "Stop").click();
    await expect(page.getByText(/couldn't find/)).toBeVisible(); // the fake says something that isn't food
  });
});

test("a blocked microphone explains itself, and typing still gets a new plan", async ({ page }) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException("no", "NotAllowedError"));
  });
  await coach(page);
  await button(page, "Tap to speak").click();
  await expect(page.getByText(/microphone is blocked/)).toBeVisible();
  await type(page, "so tired today");
  await expect(page.getByText("15 min, home")).toBeVisible();
  await button(page, /·/).click(); // move, with its date
  await expect(page).toHaveURL(/\/$/, { timeout: 15_000 });
  await expect(page.getByRole("link", { name: "Talk to Bro" })).toHaveCount(0);
});

test("an unclear answer gets one follow-up", async ({ page }) => {
  await coach(page);
  await type(page, "dunno");
  await expect(button(page, "Tap to speak")).toBeVisible();
  await expect(page.getByText("New plan")).toHaveCount(0);
  await type(page, "dunno");
  await expect(page.getByText("New plan")).toBeVisible();
});

test("an AI outage keeps the words and lets the user send again", async ({ page }) => {
  await coach(page);
  await type(page, "outage at work");
  await expect(page.getByText(/trouble connecting/)).toBeVisible();
  await expect(page.getByLabel("Your words")).toHaveValue("outage at work");
  await expect(button(page, "Low energy")).toBeEnabled(); // the way on when AI stays down
  await button(page, "Send").click();
  await expect(page.getByText("New plan")).toBeVisible();
});

for (const [words, phone] of [["chest pain", "112"], ["I feel hopeless", "14416"], ["I have a fever", null]] as const) {
  test(`safety: "${words}" never offers a workout or celebrates`, async ({ page }) => {
    await coach(page);
    await type(page, words);
    await expect(page.locator(".bro--concerned")).toBeVisible();
    if (phone) await expect(page.locator(`a[href="tel:${phone}"]`)).toBeVisible();
    else await expect(page.locator('a[href^="tel:"]')).toHaveCount(0);
    await expect(page.locator(".plan")).toHaveCount(0);
    const choices = page.locator("main button.btn--block");
    await expect(choices).toHaveCount(1);
    await choices.click();
    await expect(page.locator(".bro--celebrating")).toHaveCount(0);
    await expect(page).toHaveURL(/\/$/);
  });
}

test("a workout saves each set, survives a refresh and finishes", async ({ page }) => {
  await coach(page);
  await type(page, "no time");
  await button(page, /start/i).click();
  await expect(page).toHaveURL(/\/workout\//, { timeout: 15_000 });
  await button(page, "Log set 1").click();
  await expect(page.getByText("Rest", { exact: true })).toBeVisible();
  await button(page, "Skip").click();
  await page.reload();
  await expect(button(page, "Log set 2")).toBeVisible();
  await button(page, "Finish workout").click();
  await expect(page.getByText("Workout done. Well played!")).toBeVisible();
  await expect(page.getByText("Sets logged: 1")).toBeVisible();
});

test("food: type, review, change the amount, save, edit and remove", async ({ page }) => {
  await demo(page);
  await page.getByRole("link", { name: "Food", exact: true }).click();
  await page.getByLabel("What did you eat?").fill("200 gram rice, blorptang");
  await button(page, "Find foods").click();
  const review = page.getByRole("region", { name: "Check before saving" });
  await expect(review.getByLabel("Quantity")).toHaveValue("200");
  await expect(review.getByText("We couldn't find: blorptang")).toBeVisible();
  await review.getByLabel("Quantity").fill("0");
  await expect(button(page, "Save food")).toBeDisabled();
  await review.getByLabel("Quantity").fill("150");
  await button(page, "Dinner").click();
  await button(page, "Save food").click();
  await expect(page.getByText("Food saved")).toBeVisible();
  const entry = button(page, /Rice\s*150 gram/);
  await entry.click();
  await page.getByLabel("Quantity").fill("100");
  await button(page, "Save").click();
  await button(page, /Rice\s*100 gram/).click();
  await button(page, "Remove").click();
  await expect(button(page, /Rice\s*100 gram/)).toHaveCount(0);
  await button(page, "Previous day").click();
  await expect(page.getByText("Nothing logged for this day.")).toBeVisible();
});

test("learn: a lesson is marked read after scrolling, and guides open", async ({ page }) => {
  await demo(page);
  await page.getByRole("link", { name: "Learn" }).click();
  await expect(page.getByRole("link", { name: "A test study" })).toHaveAttribute("href", /pubmed/);
  await page.getByText("General information, not medical advice.").scrollIntoViewIfNeeded();
  await page.mouse.wheel(0, 3000);
  await expect(page.getByText("Read", { exact: true }).first()).toBeVisible();
  await button(page, "Exercises").click();
  await page.getByRole("link", { name: /squat/i }).click();
  await expect(page.getByText("General information, not medical advice.")).toBeVisible();
  await button(page, "Back").click();
  await expect(page).toHaveURL(/tab=exercises/);
});

test("a guide plays its YouTube video inside the app", async ({ page }) => {
  await page.route(/youtube/, (r) => r.fulfill({ contentType: "text/html", body: "<p>video</p>" }));
  await demo(page);
  await page.goto("/learn/exercises/goblet-squat");
  await expect(page.locator("iframe")).toHaveAttribute("src", "https://www.youtube-nocookie.com/embed/abcdefghijk");
  await expect(page.getByRole("link", { name: "Open in YouTube" })).toBeVisible();
});

test("settings: body details, targets, language and delete", async ({ page }) => {
  await demo(page);
  await page.getByRole("link", { name: "Settings" }).click();
  await page.getByLabel("Energy (kcal)").fill("900");
  await page.locator("form").filter({ hasText: "Energy" }).getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("That didn't look right.")).toBeVisible();
  await button(page, "Use estimated targets").click();
  await expect(page.getByLabel("Energy (kcal)")).not.toHaveValue("900");
  await page.getByLabel("Age (years)").fill("7");
  await page.locator("form").filter({ hasText: "Age" }).getByRole("button", { name: "Save" }).click();
  await expect(page.getByText(/age 13 to 100/)).toBeVisible();
  await button(page, "हिन्दी").click();
  await expect(page.locator("html")).toHaveAttribute("lang", "hi");
  await button(page, "English").click();
  await button(page, "Delete my data").click();
  await button(page, "Yes, delete everything").click();
  await expect(page).toHaveURL(/\/welcome$/);
  await page.goto("/");
  await expect(page).toHaveURL(/\/welcome$/);
});

test("progress shows the week, and unlogged days are never zero", async ({ page }) => {
  await demo(page);
  await page.getByRole("link", { name: "See your progress" }).click();
  await expect(page.getByText("3 of 4 done")).toBeVisible();
  await expect(page.getByText("not logged")).toHaveCount(6);
  await expect(page.getByText("Low energy", { exact: true })).toBeVisible();
});

test("admin: edit, approve, translate and publish a guide", async ({ page }) => {
  await page.goto("/admin");
  await page.getByLabel("Admin token").fill("wrong");
  await button(page, "Open").click();
  await expect(page.getByText("Wrong admin token.")).toBeVisible();
  await page.getByLabel("Admin token").fill("e2e-admin");
  await button(page, "Open").click();
  await expect(page.getByRole("heading", { name: "Daily agent" })).toBeVisible();
  const card = page.locator(".card").filter({ hasText: "exercises / plank" });
  await card.getByRole("button", { name: /plank/i }).click();
  await card.getByLabel("Title").fill("Plank, reviewed");
  await card.getByRole("button", { name: "Save, approve and translate" }).click();
  await expect(card.getByLabel("Hindi").first()).toHaveValue(/Plank, reviewed/, { timeout: 15_000 });
  await card.getByRole("button", { name: "Record and publish" }).click();
  await expect(card.getByRole("button", { name: "Listen: Bengali" })).toBeVisible({ timeout: 15_000 });
});

test("offline shows a message and keeps what was typed", async ({ page, context }) => {
  await demo(page);
  await page.getByRole("link", { name: "Food", exact: true }).click();
  await page.getByLabel("What did you eat?").fill("2 roti");
  await context.setOffline(true);
  await expect(page.getByText(/You're offline/)).toBeVisible();
  await button(page, "Find foods").click();
  await expect(page.getByText(/No connection/)).toBeVisible();
  await expect(page.getByLabel("What did you eat?")).toHaveValue("2 roti");
});
