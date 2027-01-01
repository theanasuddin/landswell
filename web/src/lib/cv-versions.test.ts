import { describe, expect, it } from "vitest";

import type { CvVersions } from "@/lib/api/client";

import { fittingOf, nameFor, startOf, usedLabel, workLabel } from "./cv-versions";

const work = [
  { value: "data_engineering", label: "Data engineering" },
  { value: "analytics", label: "Analytics" },
  { value: "ml", label: "AI and machine learning" },
];
const known = (names: string[]) => ({ work, at_most: 8, items: names.map((name) => ({ name })) }) as CvVersions;

describe("what a version is for", () => {
  it("is written the way a sentence goes", () => {
    expect(workLabel([], work)).toBe("");
    expect(workLabel(["ml"], work)).toBe("AI and machine learning");
    expect(workLabel(["analytics", "data_engineering"], work)).toBe("data engineering and analytics");
  });

  it("gives it a name to begin with, unless another one has it", () => {
    expect(nameFor(["data_engineering", "ml"], known([]))).toBe("Data engineering jobs");
    expect(nameFor(["data_engineering"], known(["data engineering Jobs"]))).toBe("");
    expect(nameFor([], known([]))).toBe("");
  });
});

it("counts the applications that start from it", () => {
  const said = [0, 1, 4].map((used_by) => usedLabel({ used_by }));
  expect(said).toEqual([
    "no application starts from it yet",
    "one application starts from it",
    "4 applications start from it",
  ]);
});

it("finds the version that a CV starts from, and the one for its kind of work", () => {
  const versions = [{ id: "a", name: "Backend" }, { id: "b", name: "Data jobs" }];
  const start = { version: "a", fitting: "b", versions, roles: [] };
  expect(startOf(start)?.name).toBe("Backend");
  expect(fittingOf(start)?.name).toBe("Data jobs");
  expect(startOf({ ...start, version: null })).toBeUndefined();
});
