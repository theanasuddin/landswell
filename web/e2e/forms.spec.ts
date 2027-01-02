import { expect, leaveDemo, openDemo, test } from "./visitor";

test("a visitor answers what an employer's form asks", async ({ page }) => {
  await openDemo(page);
  await page.goto("/applications");
  await page.getByRole("link", { name: /Backend Developer/ }).filter({ visible: true }).first().click();
  const answers = page.getByRole("region", { name: "Questions in the form" });

  await test.step("the form is there already, sorted by who can answer", async () => {
    await expect(answers.getByRole("heading", { name: "What Kaarnavene Labs asks" })).toBeVisible();
    await expect(answers.getByRole("checkbox", { name: /something slow that you made fast/ })).toBeChecked();
    await expect(answers.getByRole("checkbox", { name: /salary expectations/ })).not.toBeChecked();
    await answers.getByText(/^What you pick or fill in there/).click();
    await expect(answers.getByRole("button", { name: "Copy" }).first()).toBeVisible();
  });

  await test.step("the picked questions are added, and the rest is put away", async () => {
    await answers.getByRole("checkbox", { name: /salary expectations/ }).check();
    // With recordings of a model at work, they get answered too.
    const answer = answers.getByRole("button", { name: "Answer 3 questions" });
    const recorded = await answer.isVisible();
    await (recorded ? answer : answers.getByRole("button", { name: "Add 3 questions" })).click();
    await expect(answers.getByRole("listitem", { name: /something slow that you made fast/ })).toBeVisible();
    await expect(answers.getByRole("heading", { name: "What Kaarnavene Labs asks" })).toHaveCount(0);
    for (const question of recorded ? [/something slow that you made fast/, /warm Friday in July/] : []) {
      const one = answers.getByRole("listitem", { name: question });
      await expect(one.getByText(/\d+ of \d+ characters/)).toBeVisible({ timeout: 60_000 });
      await expect(one.getByRole("button", { name: "Edit" })).toBeVisible();
    }
  });

  await test.step("what she told another employer about her pay comes back", async () => {
    const pay = answers.getByRole("listitem", { name: /salary expectations/ });
    await pay.getByRole("button", { name: "Start from this" }).click();
    await pay.getByRole("button", { name: "Save" }).click();
    await expect(pay.getByText(/^Yours, \d+ of 255 characters/)).toBeVisible();
  });

  await test.step("a whole form can be pasted too", async () => {
    await answers.getByRole("button", { name: "Add another question" }).click();
    await answers
      .getByLabel("A question from the form, or the whole form")
      .fill("First name *\nEmail *\nWhy do you want to work with us? *\nMax 800 characters\nHow did you hear about us?\nSelect...");
    await answers.getByRole("button", { name: "Find the questions" }).click();
    await expect(answers.getByRole("checkbox", { name: /^Why do you want to work with us/ })).toBeChecked();
    await expect(answers.getByText("up to 800 characters", { exact: false }).first()).toBeVisible();
    await answers.getByRole("button", { name: "Add 1 question" }).click();
    await expect(answers.getByRole("listitem", { name: /^Why do you want to work with us/ })).toBeVisible();
  });

  await test.step("a model goes through her CV", async () => {
    await page.getByRole("region", { name: "CV", exact: true }).getByRole("link").first().click();
    await expect(page.getByRole("heading", { level: 1, name: "CV for Kaarnavene Labs" })).toBeVisible();
    const watch = page.getByRole("button", { name: "Watch a model look at it" });
    await expect(page.getByText(/^The demo asks no models/)).toBeVisible();
    // There's no recording in the first hours after its instructions have changed.
    if (!(await watch.isVisible())) return;
    await watch.click();
    await expect(page.getByRole("heading", { name: "Looking for what to change" })).toBeVisible();
    await expect(page.getByRole("heading", { name: /^\d+ suggestions? to look at/ })).toBeVisible({ timeout: 60_000 });
  });

  await leaveDemo(page);
});
