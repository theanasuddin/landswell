import { describe, expect, it } from "vitest";

import { codePath, safeNextPath } from "./redirect";

describe("safeNextPath", () => {
  it("keeps paths on this site, with their query and hash", () => {
    expect(safeNextPath("/jobs?sort=new#top")).toBe("/jobs?sort=new#top");
  });

  it.each([
    ["missing", null],
    ["empty", ""],
    ["another site", "https://evil.example/today"],
    ["protocol-relative", "//evil.example"],
    ["backslash trick", "/\\evil.example"],
    ["tab trick", "/\t/evil.example"],
    ["relative", "jobs"],
    ["sign-in loop", "/sign-in?next=/today"],
    ["code page loop", "/sign-in/code?next=/today"],
    ["auth route", "/auth/confirm"],
  ])("falls back for %s", (_, value) => {
    expect(safeNextPath(value)).toBe("/today");
  });
});

it("keeps the page they wanted while they type a code, and no other site", () => {
  expect(codePath("/jobs?q=c%2B%2B")).toBe("/sign-in/code?next=%2Fjobs%3Fq%3Dc%252B%252B");
  expect(codePath("https://evil.example")).toBe("/sign-in/code?next=%2Ftoday");
});
