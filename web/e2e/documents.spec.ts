import { expect, fileFrom, leaveDemo, openDemo, test } from "./visitor";

test("a visitor sends documents along", async ({ page }) => {
  await openDemo(page);
  const menu = page.getByRole("navigation", { name: "Main" });
  const documents = page.getByRole("region", { name: "Certificates, diplomas and more" });
  const ofWork = documents.getByRole("listitem").filter({ hasText: "Work certificate" });

  await test.step("a personal identity code goes under a bar", async () => {
    await menu.getByRole("link", { name: "Documents" }).click();
    await expect(documents.getByRole("listitem")).toHaveCount(4);
    await expect(ofWork).toContainText("Shows your personal identity code");
    await ofWork.getByRole("link").click();
    await expect(page.getByRole("img", { name: /^Page 1 of Work certificate/ })).toBeVisible();
    await page.getByRole("button", { name: "Cover it" }).click();
    await expect(page.getByText(/^Covered: your personal identity code\./)).toBeVisible();
    const covered = await fileFrom(page, page.getByRole("button", { name: "Download the PDF" }));
    expect(covered.name).toBe("Mira-Lind-Work-Certificate-Saunavuoro.pdf");
    expect(covered.content.subarray(0, 5).toString()).toBe("%PDF-");
  });

  await test.step("a skill from a document gets onto the profile", async () => {
    await page.getByRole("button", { name: "Add Redis" }).click();
    await expect(page.getByText("It's on your profile now.")).toBeVisible();
    await page.getByRole("link", { name: "Back to documents" }).click();
    await expect(ofWork).not.toContainText("Shows your personal identity code");
    await menu.getByRole("link", { name: "Profile" }).click();
    await expect(page.getByRole("region", { name: "Skills" })).toContainText("Redis");
  });

  await test.step("a story of their own, for interviews and letters", async () => {
    const about = page.getByRole("region", { name: "More about you" });
    await about.getByRole("button", { name: "What you're proud of" }).click();
    await about.getByRole("textbox").fill("The map of late buses hangs in the student union. People still stop to look at it.");
    await about.getByRole("button", { name: "Save" }).click();
    await expect(about.getByRole("button", { name: "Edit: What you're proud of" })).toBeFocused();
  });

  await test.step("a version of the CV for data jobs, and a job that starts from it", async () => {
    await menu.getByRole("link", { name: "Documents" }).click();
    await page.getByRole("link", { name: "Data jobs" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Data jobs" })).toBeVisible();
    await page.getByRole("button", { name: "Edit the skills" }).click();
    const skills = page.getByRole("textbox", { name: "Skills" });
    await expect(skills).toHaveValue(/^Python, SQL/);
    await skills.fill("SQL, Python, PostgreSQL");
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByText("SQL, Python, PostgreSQL", { exact: true })).toBeVisible();

    await menu.getByRole("link", { name: "Documents" }).click();
    await page.getByRole("region", { name: "CVs from your profile" }).getByRole("link", { name: /^Backend Developer/ }).click();
    const start = page.getByRole("group", { name: "Starts from" });
    await start.getByText("Data jobs", { exact: true }).click();
    await expect(page.getByRole("link", { name: "Open Data jobs" })).toBeVisible();
    await expect(page.getByRole("article", { name: "Your CV for this job" })).toContainText("SQL, Python, PostgreSQL");
    await start.getByText("Your profile", { exact: true }).click();
    await expect(page.getByText("None of your versions is for this kind of job.")).toBeVisible();
  });

  await test.step("everything for one job, with names that need no change", async () => {
    await menu.getByRole("link", { name: "Applications" }).click();
    await page.getByRole("link", { name: "Backend Developer (Python)" }).click();
    const pack = page.getByRole("region", { name: "What to send" });
    await expect(pack.getByText("The ad asks for a CV, a cover letter and samples of your work.")).toBeVisible();
    // The letter is a draft, so the CV and the work sample go without it.
    await expect(pack.getByRole("checkbox", { name: "Cover letter" })).toBeDisabled();
    await expect(pack.getByRole("checkbox", { name: "Work sample, Bus times on a map" })).toBeChecked();
    await pack.getByText("5 more documents that we'd leave out").click();
    await pack.getByRole("checkbox", { name: "Reference letter, Aksel Rannik" }).click();
    const zip = await fileFrom(page, pack.getByRole("button", { name: "3 files in a ZIP" }));
    expect(zip.name).toBe("Mira-Lind-Application-Kaarnavene-Labs.zip");
    // The names of the files in it, in the order they'd go out.
    const names = zip.content.toString("latin1").match(/Mira-Lind-[\w-]+\.pdf/g);
    expect([...new Set(names)]).toEqual([
      "Mira-Lind-CV-Kaarnavene-Labs.pdf",
      "Mira-Lind-Reference-Letter-Aksel-Rannik.pdf",
      "Mira-Lind-Work-Sample-Bus-Times-on-a-Map.pdf",
    ]);
    await pack.getByRole("button", { name: "Back to our suggestion" }).click();
    await expect(pack.getByRole("button", { name: "2 files in a ZIP" })).toBeVisible();
  });

  await test.step("a text of their own for this job, in the design of the CV", async () => {
    const pack = page.getByRole("region", { name: "What to send" });
    await pack.getByRole("button", { name: "Make a document" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByText("A text of your own", { exact: true }).click();
    await dialog.getByText("Short bio", { exact: true }).click();
    await dialog.getByRole("button", { name: "Make it" }).click();
    await page.getByRole("textbox", { name: "Text of Part 1" }).fill("Mira keeps the booking of shared saunas running.");
    await page.getByRole("button", { name: "Save changes" }).click();
    await expect(page.getByRole("img", { name: "The document" })).toBeVisible();
    const bio = await fileFrom(page, page.getByRole("button", { name: "Download PDF" }));
    expect(bio.name).toBe("Mira-Lind-Short-Bio-Kaarnavene-Labs.pdf");
    await page.getByRole("link", { name: "Back to the application" }).click();
    await expect(pack.getByRole("checkbox", { name: "Short bio" })).toBeChecked();
    await expect(pack.getByRole("button", { name: "3 files in a ZIP" })).toBeVisible();
  });

  await test.step("an open application to an employer, for work that nobody has advertised", async () => {
    await page.getByRole("link", { name: "Kaarnavene Labs", exact: true }).click();
    await page.getByRole("link", { name: "Write an open application" }).click();
    await expect(page.getByLabel("Employer")).toHaveValue("Kaarnavene Labs");
    await page.getByText("Data engineering", { exact: true }).click();
    await page.getByRole("button", { name: "Put it on your board" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Data engineering" })).toBeVisible();
    await expect(page.getByRole("region", { name: "What jobs like this ask for" })).toContainText("SQL");
    await expect(page.getByText("The application itself, a follow-up, a thank-you.")).toBeVisible();
    await menu.getByRole("link", { name: "Applications" }).click();
    await expect(page.getByRole("listitem").filter({ hasText: "Open application" })).toContainText("Kaarnavene Labs");
  });

  await leaveDemo(page);
});
