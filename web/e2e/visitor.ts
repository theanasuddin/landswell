import { readFile } from "node:fs/promises";

import { expect, test as base, type Locator, type Page } from "@playwright/test";

export const API = process.env.API_URL ?? "https://landswell-api.vercel.app";

/** Fails a test when something went wrong behind the page, even if nobody would have seen it. */
export const test = base.extend<{ problems: string[] }>({
  problems: [
    async ({ page }, provide) => {
      const problems: string[] = [];
      page.on("pageerror", ({ message }) => problems.push(message));
      page.on("console", (message) => {
        if (message.type() === "error") problems.push(`${message.text()} (${message.location().url})`);
      });
      await provide(problems);
      expect(problems, "what the browser complained about").toEqual([]);
    },
    { auto: true },
  ],
});

/** Opens a copy of the demo from the first page, and waits until it's there. */
export async function openDemo(page: Page): Promise<void> {
  await page.goto("/");
  await page.getByRole("button", { name: "Try the demo" }).first().click();
  await expect(page.getByRole("heading", { level: 1, name: "Hi, Mira" })).toBeVisible();
}

/** Takes the tour to its end. At every stop something has the light, and the card doesn't lie on it. */
export async function takeTour(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Show me around" }).first().click();
  const card = page.getByRole("dialog");
  for (let stop = 1; stop <= 6; stop++) {
    await expect(card.getByText(`${stop} of 6`)).toBeVisible();
    const apart = async () => {
      const [light, over] = [await page.getByTestId("light").boundingBox({ timeout: 1_000 }), await card.boundingBox()];
      if (!light || !over) return false;
      const beside = light.x + light.width <= over.x || over.x + over.width <= light.x;
      return beside || light.y + light.height <= over.y || over.y + over.height <= light.y;
    };
    await expect.poll(() => apart().catch(() => false), `stop ${stop} of the tour`).toBe(true);
    await card.getByRole("button", { name: stop < 6 ? "Next" : "Done" }).click();
  }
  await expect(card).toBeHidden();
  await expect(page).toHaveURL(/\/today$/);
}

/** Watches a letter being written, to the end. False while no model has written one to show.
 * Checks that are new find something in the letter from before now and then. It stays until a
 * model has written the next one, half an hour later or so. */
export async function watchLetter(letter: Locator): Promise<boolean> {
  await expect(letter.getByRole("button", { name: "Edit" })).toBeVisible();
  const watch = letter.getByRole("button", { name: "Watch it being written" });
  if (!(await watch.isVisible())) return false;
  await watch.click();
  await expect(letter.getByRole("list", { name: "Steps" })).toContainText("Chose what goes in");
  const checked = letter.getByText(/^(?:Every sentence rests on|\d+ sentences? )/).first();
  await expect(checked).toBeVisible({ timeout: 60_000 });
  return true;
}

/** What a button downloads. */
export async function fileFrom(page: Page, button: Locator): Promise<{ name: string; content: Buffer }> {
  const [file] = await Promise.all([page.waitForEvent("download"), button.click()]);
  return { name: file.suggestedFilename(), content: await readFile(await file.path()) };
}

/** Throws the copy away, so there's room for people. A page that still asks for something after that
 * gets a refusal, so it's from one that has loaded and gone quiet. */
export async function leaveDemo(page: Page): Promise<void> {
  await page.goto("/today", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Leave the demo" }).first().click();
  await expect(page).toHaveURL("/");
}

export { expect, type Page };
