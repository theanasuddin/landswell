import { API, expect, fileFrom, leaveDemo, openDemo, takeTour, test, watchLetter } from "./visitor";

test("a visitor tries what the demo has to offer", async ({ page }) => {
  const menu = page.getByRole("navigation", { name: "Main" });
  const goTo = (name: string) => menu.getByRole("link", { name }).click();

  await test.step("the first page says how many jobs there are", async () => {
    await page.goto("/");
    await expect(page.getByRole("list", { name: "Right now" })).toContainText(/\d ?open jobs/);
  });
  await openDemo(page);

  await test.step("the tour", () => takeTour(page));

  await test.step("why a job got its score", async () => {
    await page.getByRole("link", { name: "See why a job got its score" }).click();
    await expect(page.getByRole("heading", { name: "What they ask for" })).toBeVisible();
    await expect(page.getByRole("region", { name: "How well it fits you" })).toContainText(/\d+/);
  });

  await test.step("a search", async () => {
    await goTo("Jobs");
    const results = page.getByRole("region", { name: /^\d.* jobs?/ });
    const count = results.getByRole("heading", { level: 2 });
    const all = await count.innerText();
    await page.getByRole("button", { name: "More filters" }).click();
    await page.getByRole("button", { name: "Pay in the ad" }).click();
    await expect(count).not.toHaveText(all);
    await expect(results.getByRole("listitem").first()).toContainText(/ (an hour|a day|a month|a year)/);
    await page.getByRole("button", { name: "Pay in the ad" }).click();
    await expect(count).toHaveText(all);
    await page.getByRole("searchbox", { name: "Search jobs" }).fill("python");
    await expect(count).not.toHaveText(all);
    await expect(results.getByRole("listitem").first()).toBeVisible();
    const kept = page.getByRole("navigation", { name: "Your searches" });
    await kept.getByRole("link", { name: "Remote, no Finnish needed", exact: true }).click();
    await expect(page).toHaveURL(/mode=remote/);
    await expect(page.getByRole("button", { name: "Delete this search" })).toBeVisible();
  });

  await test.step("the same search on other sites", async () => {
    await page.getByRole("button", { name: "Search others too" }).click();
    const others = page.getByRole("region", { name: "Search other job sites" });
    await others.getByLabel("Words").fill("data engineer");
    await expect(others.getByRole("link", { name: /^Duunitori/ })).toHaveAttribute(
      "href",
      "https://duunitori.fi/tyopaikat?haku=data+engineer&alue=tampere",
    );
  });

  await test.step("the agent at work", async () => {
    await goTo("Agent");
    await page.getByRole("region", { name: "Pick a goal" }).getByRole("button").first().click();
    await expect(page).toHaveURL(/\/agent\/[0-9a-f-]{36}$/);
    // Some goals end with a question. The run is over when it says what it took.
    const yes = page.getByRole("button", { name: /^(Save|Change|Make) / });
    const facts = page.getByText(/\d tokens?, /).filter({ visible: true });
    await expect(yes.or(facts).first()).toBeVisible({ timeout: 60_000 });
    if (await yes.isVisible()) await yes.click();
    await expect(facts.first()).toBeVisible({ timeout: 60_000 });
  });

  await test.step("a letter with a sentence in doubt", async () => {
    await goTo("Today");
    await page.getByRole("link", { name: "Settle a sentence in a cover letter" }).click();
    const letter = page.getByRole("region", { name: "Cover letter" });
    await letter.getByRole("button", { name: "Look at it" }).click();
    await expect(letter.getByRole("button", { name: "Approve" })).toBeDisabled();
    await page.getByRole("button", { name: "Take it out" }).click();
    await letter.getByRole("button", { name: "Approve" }).click();
    await expect(letter.getByText(/^Approved/).first()).toBeVisible();
    await letter.getByRole("button", { name: "Add to the page" }).click();
    await letter.getByRole("textbox", { name: "A paragraph of your own" }).fill("I could start on 1 March.");
    await letter.getByRole("button", { name: "Save" }).click();
    await expect(letter.getByText("I could start on 1 March.")).toBeVisible();
    const pdf = await fileFrom(page, letter.getByRole("button", { name: "Download PDF" }));
    expect(pdf.name).toMatch(/^Mira-Lind-Cover-Letter-[\w-]+\.pdf$/);
    expect(pdf.content.subarray(0, 5).toString()).toBe("%PDF-");
    const word = await fileFrom(page, letter.getByRole("button", { name: "Download for Word" }));
    expect(word.name).toBe(pdf.name.replace(/pdf$/, "docx"));
    await letter.getByRole("button", { name: "See what goes with it" }).click();
    const pack = page.getByRole("region", { name: "What to send" });
    const all = await fileFrom(page, pack.getByRole("button", { name: "All in one PDF" }));
    expect(all.name).toMatch(/^Mira-Lind-Application-[\w-]+\.pdf$/);
    expect(all.content.length).toBeGreaterThan(pdf.content.length);
  });

  await test.step("a letter being written", async () => {
    const letter = page.getByRole("region", { name: "Cover letter" });
    if (!(await watchLetter(letter))) return;
    await letter.getByRole("button", { name: "More for this letter" }).click();
    await page.getByRole("menuitem", { name: "Switch to the other version" }).click();
    await expect(letter.getByText(/^Approved/).first()).toBeVisible();
  });

  await test.step("what's known about the employer, and words of their own", async () => {
    await page.getByRole("link", { name: "See it all, or add what you know" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Kaarnavene Labs" })).toBeVisible();
    const known = page.getByRole("region", { name: "What's known about them" });
    await known.getByRole("button", { name: "Their words" }).first().click();
    await expect(known.getByText(/^“We began with one guest harbour/)).toBeVisible();
    await known.getByRole("button", { name: /^Cross out: They're 14 people/ }).click();
    await expect(known.getByRole("button", { name: /^Bring back: They're 14 people/ })).toBeVisible();
    await page.getByRole("textbox", { name: "What you know about them" }).fill("Their stand at the boat fair was full.");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page.getByRole("status").filter({ hasText: /^Saved$/ })).toBeVisible();
    await page.getByRole("link", { name: "Back to your application" }).click();
    await expect(page.getByRole("region", { name: "About Kaarnavene Labs" })).not.toContainText("14 people");
  });

  await test.step("another design for the letter", async () => {
    await page.getByRole("link", { name: "Change the design" }).click();
    const picture = page.getByRole("img", { name: "The letter" });
    await expect(picture).toBeVisible();
    const classic = await picture.getAttribute("src");
    await page.getByRole("radiogroup", { name: "Style" }).getByText("Shoreline", { exact: true }).click();
    await expect(picture).not.toHaveAttribute("src", classic!);
    await expect(page.getByRole("status").filter({ hasText: /^(Saved)?1 page/ })).toBeVisible();
  });

  await test.step("a signature drawn with the mouse", async () => {
    const signature = page.getByRole("img", { name: "Your signature" }).locator("path");
    const hers = await signature.getAttribute("d");
    await page.getByRole("button", { name: "Change it" }).click();
    const sheet = page.getByRole("img", { name: "A sheet of paper to sign on" });
    await sheet.hover();
    await page.mouse.down();
    await sheet.hover({ position: { x: 40, y: 60 } });
    await sheet.hover({ position: { x: 90, y: 20 } });
    await page.mouse.up();
    await page.getByRole("button", { name: "Use it" }).click();
    await expect(signature).not.toHaveAttribute("d", hers!);
  });

  await test.step("what software reads in the CV, with headings in Finnish and one of their own", async () => {
    await page.getByRole("radiogroup", { name: "What to look at" }).getByText("CV", { exact: true }).click();
    await expect(page.getByRole("img", { name: "The CV" })).toBeVisible();
    await page.getByRole("radiogroup", { name: "Headings in" }).getByText("Finnish").click();
    await page.getByRole("button", { name: "Change the heading Taidot" }).click();
    await page.getByRole("textbox", { name: "Heading for Skills" }).fill("Osaaminen");
    await page.keyboard.press("Enter");
    await page.getByRole("button", { name: "What software reads" }).click();
    const text = page.getByRole("region", { name: "The text in the PDF" });
    await expect(text).toContainText(/työkokemus/i);
    await expect(text).toContainText(/osaaminen/i);
    await expect(page.getByText("All of it comes through.")).toBeVisible();
    await expect(text).toContainText("Bus times on a map");
    await page.keyboard.press("Escape");
  });

  await test.step("a project that stays off the CV", async () => {
    await page.getByRole("button", { name: "Projects 1 on your CV" }).click();
    const project = page.getByRole("checkbox", { name: "Bus times on a map" });
    await project.click();
    await expect(project).not.toBeChecked();
    await expect(page.getByRole("button", { name: "Projects 0 of 1 on your CV" })).toBeVisible();
    await page.getByRole("button", { name: "What software reads" }).click();
    const text = page.getByRole("region", { name: "The text in the PDF" });
    await expect(text).toContainText(/osaaminen/i);
    await expect(text).not.toContainText("Bus times on a map");
    await page.keyboard.press("Escape");
  });

  await test.step("what people notice in the CV", async () => {
    await page.getByRole("link", { name: /^What people notice/ }).click();
    const list = page.getByRole("region", { name: "What people notice" });
    const missing = "There's no phone number on it.";
    await list.getByRole("button", { name: `Add it: ${missing}` }).click();
    await expect(page.getByRole("textbox", { name: /^Phone/ })).toBeFocused();
    await page.keyboard.type("+358 40 555 0101");
    const headline = page.getByRole("textbox", { name: "Headline" });
    await headline.fill("Backend develper");
    await page.getByRole("button", { name: "Save changes" }).click();
    await expect(list.getByText(missing)).toBeHidden();
    await list.getByRole("button", { name: /^Change to “developer”/ }).click();
    await expect(headline).toHaveValue("Backend developer");
  });

  await test.step("a card on the board", async () => {
    await goTo("Applications");
    await page.getByRole("button", { name: /^Move or remove Backend Developer \(Python\)/ }).click();
    await page.getByRole("menuitem", { name: /Applied/ }).click();
    const applied = page.getByRole("region", { name: /^Applied/ });
    await expect(applied.getByRole("link", { name: "Backend Developer (Python)" })).toBeVisible();
  });

  await test.step("everything the app keeps, in one file", async () => {
    await page.getByRole("link", { name: "Settings", exact: true }).filter({ visible: true }).click();
    await expect(page.getByRole("region", { name: "Daily limits" }).getByRole("listitem").first()).toContainText("left");
    await expect(page.getByRole("region", { name: "Models" })).toContainText("The demo asks no models.");
    const employers = page.getByRole("region", { name: "Employers" });
    await employers.getByRole("button", { name: /^All \d+ employers$/ }).click();
    const sites = employers.getByRole("region", { name: "Job sites" }).getByRole("listitem");
    await expect(sites.first()).toBeVisible();
    // Nothing fails when somebody else's site is down, but the log says which ones aren't read.
    const unread = employers.getByRole("listitem").filter({ hasText: /Not read/ });
    for (const line of [...(await sites.allInnerTexts()), ...(await unread.allInnerTexts())]) {
      console.log(line.replace(/\s+/g, " "));
    }
    const button = page.getByRole("region", { name: "Your data" }).getByRole("button", { name: "Download" });
    const everything = JSON.parse((await fileFrom(page, button)).content.toString());
    expect(everything.profiles[0].full_name).toBe("Mira Lind");
    expect(everything.preferences[0].document_design).toMatchObject({
      style: "shoreline",
      called: { fi: { skills: "Osaaminen" } },
    });
    expect(everything.signatures[0].ink.shapes).toHaveLength(1);
    expect(everything.profile_items).toContainEqual(
      expect.objectContaining({ title: "Bus times on a map", on_cv: false }),
    );
  });

  await leaveDemo(page);
});

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });

  test("every page fits", async ({ page, context, request }) => {
    await openDemo(page);
    await test.step("the tour", () => takeTour(page));
    const key = (await context.cookies()).find(({ name }) => name === "cp-demo")!.value;
    const read = async (path: string) =>
      (await request.get(API + path, { headers: { Authorization: `Bearer ${key}` } })).json();
    const { items } = await read("/applications");
    const [application] = items;
    const [paper] = (await read("/attachments")).items;
    const invited = `/applications/${items.find(({ interview }: { interview: object | null }) => interview).id}`;
    const pages = ["/today", "/jobs", `/jobs/${application.job.id}`, "/jobs/add", "/applications"]
      .concat([`/applications/${application.id}`, `/applications/${application.id}/compare`, "/documents"])
      .concat([`/documents/attachments/${paper.id}`, "/documents/design", "/documents/writing", "/profile", "/insights"])
      .concat([`${invited}/interview`, `${invited}/interview/practice`, "/agent", "/settings", "/privacy"]);
    for (const path of pages) {
      await test.step(path, async () => {
        await page.goto(path);
        await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
        await page.waitForLoadState("networkidle");
        const tooWide = () => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        expect(await tooWide(), "pixels it's too wide").toBeLessThanOrEqual(0);
      });
    }
    await page.goto("/today");
    await leaveDemo(page);
  });
});

test("nobody gets in without a key", async ({ page, request, baseURL }) => {
  await page.goto("/today");
  await expect(page).toHaveURL(/\/sign-in\?/);

  const status = async (path: string) => (await request.get(API + path)).status();
  expect(await status("/me")).toBe(401);
  expect(await status("/internal/tick")).toBe(405);
  expect((await request.post(`${API}/internal/tick`)).status()).toBe(403);
  // A guess at somebody's copy of the demo.
  const guess = await request.get(`${API}/me`, { headers: { Authorization: "Bearer demo_guess" } });
  expect(guess.status()).toBe(401);

  for (const url of [`${baseURL}/`, `${API}/health`]) {
    const headers = (await request.get(url)).headers();
    expect(headers["content-security-policy"], url).toContain("frame-ancestors 'none'");
    expect(headers["x-content-type-options"], url).toBe("nosniff");
  }
  const reports = await (await request.get(`${baseURL}/.well-known/security.txt`)).text();
  expect(new Date(/^Expires: (.+)$/m.exec(reports)![1]).getTime(), "when it runs out").toBeGreaterThan(Date.now());
  // On your own computer the API shows its docs.
  if (API.startsWith("https:")) expect(await status("/docs")).toBe(404);
});

test("an app such as Claude finds its way in", async ({ page, request, baseURL }) => {
  // All it has is the address that someone gave it. The rest follows from the answers.
  const address = `${baseURL}/mcp`;
  const shut = await request.post(address, { data: {} });
  expect(shut.status()).toBe(401);
  const about = /resource_metadata="([^"]+)"/.exec(shut.headers()["www-authenticate"])![1];
  const door = await (await request.get(about)).json();
  expect(door.resource).toBe(address);
  const keys = await (
    await request.get(`${door.authorization_servers[0]}/.well-known/oauth-authorization-server`)
  ).json();
  expect(keys.issuer).toBe(door.authorization_servers[0]);
  const code = await request.post(keys.token_endpoint, { form: { grant_type: "authorization_code", code: "lw_guess" } });
  expect([code.status(), (await code.json()).error]).toEqual([400, "invalid_grant"]);

  // Nobody lets one in without signing in first, and then they're back at the question.
  await page.goto(`${keys.authorization_endpoint}?client_id=x`);
  await expect(page).toHaveURL(/\/sign-in\?next=%2Fconnect%3Fclient_id%3Dx$/);
});

test("anyone can see whether everything runs", async ({ page }) => {
  await page.goto("/status");
  const parts = page.getByRole("region", { name: "Part by part" });
  await expect(parts.getByRole("heading", { name: "The scheduler" })).toBeVisible();
  // Which ones don't is for the workflow Watch.
  for (const line of await parts.getByRole("listitem").allInnerTexts()) console.log(line.replace(/\s+/g, " "));
});

test("a code from the phone is asked for on a page of its own", async ({ page }) => {
  await page.goto("/sign-in/code?next=/jobs");
  await page.getByLabel("Code from your phone").fill("123 456");
  await page.getByRole("button", { name: "Sign in" }).click();
  // Nobody has signed in with their email before.
  await expect(page.getByText("Sign in with your email first.")).toBeVisible();
});

test("a link from an email waits for its button", async ({ page }) => {
  // Some mail programs open every link to check it, and ours work once.
  await page.goto("/auth/confirm?token_hash=made-up&type=invite");
  await expect(page).toHaveURL(/\/sign-in\/link\?/);
  await page.getByRole("button", { name: "Accept the invite" }).click();
  // Supabase has never seen this one.
  await expect(page).toHaveURL(/\/sign-in\?error=invite_expired$/);
  await expect(page.getByText("Type the email address it went to")).toBeVisible();
});

test("the film plays", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Watch the film" }).click();
  const second = () => page.locator("video").evaluate((film: HTMLVideoElement) => film.currentTime);
  await expect.poll(second).toBeGreaterThan(0.5);
  await page.getByRole("region", { name: "What it shows" }).getByRole("button").last().click();
  await expect.poll(second).toBeGreaterThan(60);
});
