import { expect, test, type APIRequestContext, type Browser, type Page } from "@playwright/test";
import { button, fakeGoogle, fillProfile, signUp, unique } from "./helpers";

/** A set-up user with their own browser window, on the Community screen. */
async function person(browser: Browser, request: APIRequestContext, handle: string, name: string) {
  const account = { email: `${handle}@example.com`, password: "correct horse", lang: "en" };
  const { token } = await (await request.post("/api/account/signup", { data: account })).json();
  const headers = { Authorization: `Bearer ${token}` };
  await request.put("/api/community/me", { headers, data: { handle, name, bio: "" } });
  await request.patch("/api/me", { headers, data: { goal: "stay_fit", gym_days: ["mon"], gym_time: "19:00", diet: "vegan" } });
  const page = await (await browser.newContext()).newPage();
  await page.addInitScript((t) => localStorage.setItem("gymbro.token", t), token);
  await page.goto("/community");
  return page;
}
async function share(page: Page, text: string, everyone = false) {
  await button(page, "Share something").click();
  await page.getByLabel("Your post").fill(text);
  if (everyone) await button(page, "Everyone").click();
  await button(page, "Post").last().click();
  await expect(page.getByText("Posted", { exact: true })).toBeVisible();
}

test("two friends: request by username, share, like and comment", async ({ browser, request }) => {
  const [asha, bina, secret] = [`asha_${unique()}`, `bina_${unique()}`, `Friends only ${unique()}`];
  const [a, b] = [await person(browser, request, asha, "Asha"), await person(browser, request, bina, "Bina")];
  await share(a, secret);

  await button(b, "People").click();
  await expect(b.getByText("No friends yet.")).toBeVisible();
  await b.getByLabel("Search by username").fill(`@${asha}`);
  await button(b, "Add friend: Asha").click();
  await expect(button(b, "Cancel request: Asha")).toBeVisible();
  await b.goto(`/community/${asha}`);
  await expect(b.getByText(secret)).toHaveCount(0); // not friends yet

  await a.goto("/community");
  await button(a, "People (1)").click();
  await button(a, "Accept: Bina").click();
  await expect(a.getByRole("heading", { name: "Friends", exact: true })).toBeVisible();
  await expect(button(a, "People (1)")).toHaveCount(0);

  await b.goto("/community");
  await expect(b.getByText(secret)).toBeVisible();
  await button(b, "Like: 0").click();
  await expect(button(b, "Like: 1")).toBeVisible();
  await expect(button(b, "Share", )).toHaveCount(1); // "Share something" only: friends' posts have no link
  await b.getByRole("link", { name: "Comments: 0" }).click();
  await b.getByLabel("Write a comment").fill("Well done <b>Asha</b>");
  await button(b, "Send").click();
  await expect(b.getByText("Well done <b>Asha</b>")).toBeVisible();

  await a.goto(`/community/${bina}`);
  await button(a, "Block").click();
  await button(a, "Block").last().click();
  await expect(button(a, "Unblock")).toBeVisible();
  await b.reload();
  await b.goto(`/community/${asha}`);
  await expect(b.getByText("We couldn't find that.").first()).toBeVisible();
});

test("a public article can be read in full, linked and deleted", async ({ browser, request }) => {
  const page = await person(browser, request, `asha_${unique()}`, "Asha");
  const title = `My journey ${unique()}`;
  await button(page, "Share something").click();
  await button(page, "Article").click();
  await page.getByLabel("Title").fill(title);
  await page.getByLabel("Your post").fill(`${"Step by step. ".repeat(40)}The end.`);
  await button(page, "Everyone").click();
  await button(page, "Post").last().click();
  await page.getByRole("link", { name: "Read more" }).click();
  await expect(page.getByText(/The end\.$/)).toBeVisible();

  const link = page.url();
  const guest = await (await browser.newContext()).newPage();
  await guest.goto(link); // someone new opens the shared link
  await fakeGoogle(guest);
  await guest.getByRole("link", { name: "Get started" }).click();
  await signUp(guest, `${unique()}@example.com`);
  await fillProfile(guest, `guest_${unique()}`, "Guest");
  await button(guest, "Stay fit").click();
  await button(guest, "Monday").click();
  await button(guest, "Next").click();
  await button(guest, "Next").click();
  await button(guest, "Vegan").click();
  await button(guest, "Skip").click();
  await button(guest, "Finish").click();
  await expect(guest).toHaveURL(link);
  await expect(guest.getByText(/The end\.$/)).toBeVisible();

  await button(page, "Delete post").click();
  await button(page, "Delete post").last().click();
  await expect(page).toHaveURL(/\/community$/);
  await expect(page.getByText(title)).toHaveCount(0);
});

test("the demo has sample people and can share a workout", async ({ page }) => {
  await page.goto("/");
  await button(page, "Try the demo").click();
  await page.getByRole("link", { name: "Community" }).click();
  await expect(page.getByText("What I wish I knew in my first month")).toBeVisible();
  await button(page, "People (1)").click();
  await button(page, "Accept: মিতালী").click();
  await expect(page.getByText("@mitali_moves")).toBeVisible();
  await button(page, "Share something").click();
  await page.getByLabel("Your post").fill("Felt strong");
  await page.getByLabel("Add a workout").selectOption({ index: 1 });
  await button(page, "Post").last().click();
  await expect(page.getByText("Posted", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Friends", exact: true }).click();
  await expect(page.locator(".shared-workout")).toContainText("45 min");
});

test("photos: add, remove, post and see them", async ({ browser, request }) => {
  const page = await person(browser, request, `asha_${unique()}`, "Asha");
  const picture = { name: "gym.png", mimeType: "image/png", buffer: await page.screenshot() };
  await button(page, "Share something").click();
  await page.getByTestId("photos").setInputFiles([{ name: "bad.png", mimeType: "image/png", buffer: Buffer.from("not a photo") }]);
  await expect(page.getByText("We couldn't open that photo.")).toBeVisible();
  await expect(button(page, "Post").last()).toBeDisabled();
  await page.getByTestId("photos").setInputFiles([picture, picture, picture]);
  await expect(button(page, "Add photos (3/4)")).toBeEnabled();
  await button(page, "Remove: Photo 3").click();
  await expect(button(page, "Add photos (2/4)")).toBeVisible();
  await page.screenshot({ path: "test-results/shots/photo-form.png", fullPage: true });
  await button(page, "Post").last().click(); // photos need no words
  await expect(page.getByText("Posted", { exact: true })).toBeVisible();
  const shown = page.getByRole("img", { name: "Photo by Asha" });
  await expect(shown).toHaveCount(2);
  expect(await shown.first().evaluate((el: HTMLImageElement) => el.decode().then(() => el.naturalWidth))).toBeGreaterThan(300);
  await page.screenshot({ path: "test-results/shots/photo-feed.png", fullPage: true });
  await shown.first().click();
  await expect(page).toHaveURL(/community\/post/);
  await expect(shown).toHaveCount(2);
});
