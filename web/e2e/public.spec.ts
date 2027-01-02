import { expect, test } from "./visitor";

/** Pages for people who look for work and don't know Landswell. */
test("what jobs ask for, from the first page", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: /^What jobs here ask for/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: "What tech jobs in Finland ask for right now" })).toBeVisible();
  const all = page.getByRole("region", { name: "Most wanted in all of them" });
  await expect(all.getByRole("listitem").filter({ hasText: /%$/ }).first()).toBeVisible();
  for (const fact of await page.getByRole("list", { name: "In short" }).getByRole("listitem").allInnerTexts())
    console.log(fact.replace(/\s+/g, " "));
  console.log(await page.getByText(/^[\d,]+ open jobs at \d+ employers, counted on/).innerText());

  // A kind of work further down.
  const kind = all.getByRole("navigation", { name: "Kinds of work" }).getByRole("link").first();
  const name = await kind.innerText();
  await kind.click();
  await expect(page.getByRole("heading", { level: 2, name, exact: true })).toBeInViewport();
});

test("the CV designs, and their files", async ({ page, request, baseURL }) => {
  await page.goto("/cv-designs");
  const files = await page
    .locator("main a[href^='/cv-designs/']")
    .evaluateAll((links) => [...new Set(links.map((link) => link.getAttribute("href")!))]);
  expect(files.filter((file) => file.endsWith(".pdf"))).toHaveLength(5);
  expect(files.filter((file) => file.endsWith(".tex"))).toHaveLength(5);
  for (const file of files) {
    const text = (await (await request.get(baseURL + file)).body()).subarray(0, 5_000).toString("latin1");
    expect(text, file).toContain(file.endsWith(".pdf") ? "%PDF-" : "\\documentclass");
  }
  for (const picture of await page.getByRole("img", { name: /^The CV of Mira Lind in the design/ }).all()) {
    await picture.scrollIntoViewIfNeeded();
    await expect.poll(() => picture.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(500);
  }
});

test("the guide to applying in Finland", async ({ page }) => {
  await page.goto("/applying-in-finland");
  const chapters = page.getByRole("navigation", { name: "In this guide" }).getByRole("link");
  expect(await chapters.count()).toBeGreaterThan(6);
  for (const chapter of await chapters.all()) {
    const title = await chapter.innerText();
    await chapter.click();
    await expect(page.getByRole("heading", { level: 2, name: title, exact: true })).toBeInViewport();
  }
});

test("search engines find every public page, each with a picture", async ({ page, request, baseURL }) => {
  const sitemap = await (await request.get(`${baseURL}/sitemap.xml`)).text();
  const paths = [...sitemap.matchAll(/<loc>([^<]+)<\/loc>/g)].map(([, address]) => new URL(address).pathname);
  expect(paths).toEqual(expect.arrayContaining(["/", "/skills", "/cv-designs", "/applying-in-finland"]));
  const titles = new Set<string>();
  for (const path of paths) {
    await page.goto(path);
    titles.add(await page.title());
    const meta = (name: string) => page.locator(`meta[${name}]`).first().getAttribute("content");
    expect(await meta("name=robots"), path).toMatch(/^index, follow/);
    expect((await meta("name=description"))?.length, path).toBeGreaterThan(50);
    const canonical = await page.locator("link[rel=canonical]").getAttribute("href");
    expect(new URL(canonical!).pathname).toBe(path);
    const picture = new URL((await meta("property='og:image'"))!);
    expect((await request.get(baseURL + picture.pathname + picture.search)).headers()["content-type"], path).toMatch(/^image\/(png|jpeg)$/);
    for (const data of await page.locator("script[type='application/ld+json']").allTextContents()) JSON.parse(data);
  }
  expect(titles.size, "pages with a title of their own").toBe(paths.length);
});
