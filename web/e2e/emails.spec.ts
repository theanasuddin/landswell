import { expect, leaveDemo, openDemo, test } from "./visitor";

test("a visitor writes to the person in the ad", async ({ page }) => {
  await openDemo(page);

  await test.step("Today says who's worth a few lines", async () => {
    const nudge = page.getByRole("listitem").filter({ hasText: "Write Helmi Rantala a few lines" });
    await nudge.getByRole("link", { name: "Write it" }).click();
    await expect(page).toHaveURL(/\/applications\/[0-9a-f-]{36}\?email=note#emails$/);
  });
  const emails = page.getByRole("region", { name: "Emails" });

  await test.step("the email is there at once", async () => {
    await expect(emails.getByRole("radio", { name: "Helmi Rantala" })).toBeChecked();
    await emails.getByRole("button", { name: "Write it", exact: true }).click();
    await expect(emails.getByText("Hi Helmi,")).toBeVisible();
    const open = emails.getByRole("link", { name: /^Open in/ });
    await expect(open).toHaveAttribute("href", /helmi\.rantala(@|%40)tuulikello\.example.*Hi%20Helmi/);
  });

  await test.step("once it's sent, there's a day to look for an answer", async () => {
    await emails.getByRole("button", { name: "I've sent it" }).click();
    await expect(emails.getByText(/^To Helmi Rantala, today/)).toBeVisible();
    const next = page.getByRole("region", { name: "Next step" });
    await expect(next.getByText("See if Helmi Rantala has answered")).toBeVisible();
    await expect(page.getByText("Wrote Helmi Rantala a note")).toBeVisible();
  });

  await test.step("she's among the people there from now on", async () => {
    await page.goto("/employers/tuulikello-energy");
    const people = page.getByRole("region", { name: "People" });
    await expect(people.getByRole("heading", { name: "Helmi Rantala" })).toBeVisible();
    await expect(people.getByText("You wrote to them today")).toBeVisible();
  });

  await leaveDemo(page);
});
