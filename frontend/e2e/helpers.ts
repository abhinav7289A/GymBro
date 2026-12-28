import type { Page } from "@playwright/test";

export const button = (page: Page, name: string | RegExp) => page.getByRole("button", { name });

/** Stands in for Google's script, so no test reaches Google. The test server accepts any credential. */
export async function fakeGoogle(page: Page, who = "gita") {
  await page.route("https://accounts.google.com/**", (r) => r.fulfill({ contentType: "text/javascript", body: `
    let done;
    window.google = { accounts: { id: {
      initialize: (o) => { done = o.callback; },
      renderButton: (el) => {
        const b = document.createElement("button");
        b.textContent = "Continue with Google";
        b.onclick = () => done({ credential: ${JSON.stringify(who)} });
        el.append(b);
      } } } };` }));
}

export async function signUp(page: Page, email: string) {
  await fakeGoogle(page);
  await button(page, "Create account").waitFor();
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("correct horse");
  await button(page, "Create account").click();
}

export async function fillProfile(page: Page, handle: string, name: string) {
  await page.getByLabel("Name", { exact: true }).fill(name);
  await page.getByLabel("Username").fill(handle);
  await button(page, "Next").click();
}

export const unique = () => Math.random().toString(36).slice(2, 8);
