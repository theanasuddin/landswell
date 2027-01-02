import { describe, expect, it } from "vitest";

import { boardLabel, jobsAtHref, jobSiteOf, systemName } from "./employers";

const NOW = new Date(2027, 0, 14, 12).getTime();
const read = (hoursAgo: number) => new Date(NOW - hoursAgo * 60 * 60 * 1000).toISOString();

describe("employers", () => {
  it("leads to all jobs of one, wherever they are", () => {
    expect(jobsAtHref({ slug: "greenhouse-wolt" })).toBe("/jobs?company=greenhouse-wolt&places=all");
  });

  it("knows a job site by a link", () => {
    expect(jobSiteOf("https://arbetsformedlingen.se/platsbanken/annonser/1")).toBe("Platsbanken");
    expect(jobSiteOf("https://www.himalayas.app/companies/a/jobs/b")).toBe("Himalayas");
    expect(jobSiteOf("https://valtiolle.fi/en/jobs/data-analyytikko-1/")).toBe("Valtiolle.fi");
    expect(jobSiteOf("https://jobs.example.com/1")).toBeNull();
    expect(jobSiteOf("not a link")).toBeNull();
    expect(jobSiteOf(null)).toBeNull();
  });

  it("says how many jobs are open, or since when the board can't be read", () => {
    const label = (open_jobs: number, last_success_at: string | null) =>
      boardLabel({ open_jobs, last_success_at }, NOW);
    expect(label(1204, read(3))).toBe("1,204 jobs");
    expect(label(1, read(3))).toBe("1 job");
    expect(label(0, read(23))).toBe("No jobs now");
    expect(label(9, read(25))).toBe("Not read since 13 January");
    expect(label(0, null)).toBe("Not read yet");
  });

  it("writes the systems the way they do", () => {
    expect(systemName("ashby")).toBe("Ashby");
    expect(systemName("other")).toBe("other");
  });
});
