import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { STYLES } from "@/lib/design";
import { PUBLIC_PAGES } from "@/lib/site";

const files = (...path: string[]) => readFileSync(join(process.cwd(), ...path));

describe("the designs to download", () => {
  // "python -m landswell.scripts.cv_examples" makes them, and a new style needs its own.
  it.each(STYLES.map(({ value, label }) => [label, value]))("%s has a PDF, the LaTeX and a picture", (label, value) => {
    const pdf = files("public", "cv-designs", `${label}-CV-example.pdf`);
    expect(pdf.subarray(0, 5).toString()).toBe("%PDF-");
    const latex = files("public", "cv-designs", `${label}-CV-example.tex`).toString();
    expect(latex).toContain("\\begin{document}");
    expect(latex).toContain("\\end{document}");
    expect(files("public", "cv-designs", `${value}.webp`).length).toBeLessThan(150_000);
  });
});

describe("the pictures for sharing", () => {
  // The privacy page and the demo go with the picture of the whole site.
  const own = PUBLIC_PAGES.filter((path) => existsSync(join(process.cwd(), "src/app", path, "opengraph-image.png")));

  it("are there for the pages that people pass on", () => {
    expect(own).toEqual(expect.arrayContaining(["/", "/skills", "/cv-designs", "/applying-in-finland"]));
  });

  it.each(own)("%s says in words what its picture shows", (path) => {
    expect(files("src/app", path, "opengraph-image.alt.txt").toString().trim().length).toBeGreaterThan(20);
    // Width and height stand at the start of every PNG.
    const picture = files("src/app", path, "opengraph-image.png");
    expect([picture.readUInt32BE(16), picture.readUInt32BE(20)]).toEqual([1200, 630]);
  });
});
