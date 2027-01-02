import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { AskedFor, AskedForInFinland } from "@/lib/api/numbers";

import { AskedForNow } from "./asked-for";

afterEach(cleanup);

const asked = (key: string, name: string, more: Partial<AskedFor> = {}): AskedFor => ({
  key,
  name,
  jobs: 200,
  employers: 25,
  skills: [
    { slug: "python", name: "Python", jobs: 100 },
    { slug: "aws", name: "AWS", jobs: 50 },
  ],
  finnish: { needed: 40, plus: 20, not_asked: 140 },
  years: 5,
  with_years: 99,
  pay: { low: 5200, high: 6200, jobs: 56 },
  ...more,
});

const found = (more: Partial<AskedForInFinland> = {}): AskedForInFinland => ({
  counted_at: "2027-01-02T04:05:00Z",
  all: asked("all", "All of them"),
  kinds: [
    asked("data", "Data and AI", { jobs: 50, skills: [{ slug: "sql", name: "SQL", jobs: 40 }] }),
    asked("security", "Security", { jobs: 15, skills: [{ slug: "aws", name: "AWS", jobs: 3 }], years: null, pay: null }),
  ],
  ...more,
});

/** How wide the bar beside a skill is, in percent of the widest one. */
const width = (row: HTMLElement) =>
  Number(/calc\(([\d.]+)%/.exec(row.querySelector("[aria-hidden]")!.getAttribute("style")!)![1]);

describe("what the open jobs ask for", () => {
  it("begins with the three things people ask first", () => {
    render(<AskedForNow found={found()} />);
    const short = screen.getByRole("list", { name: "In short" });
    expect(within(short).getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      "70%don't ask for Finnish. 20% need it, and for 10% it's a plus.",
      "€5,200 to €6,200a month before tax, in the middle of the 56 ads that name the pay.",
      "5 yearsof experience, in the middle of the 99 ads that name any.",
    ]);
    expect(screen.getByText("2 January 2027 at 06:05").getAttribute("datetime")).toBe("2027-01-02T04:05:00Z");
  });

  it("draws every chart to the same scale", () => {
    render(<AskedForNow found={found()} />);
    const rows = (name: string) => {
      const skills = within(screen.getByRole("region", { name })).getByRole("list", { name: /^Skills/ });
      return within(skills).getAllByRole("listitem");
    };
    // SQL, in 80% of the data jobs, is asked for the most.
    expect(rows("Data and AI").map(width)).toEqual([100]);
    expect(rows("Most wanted in all of them").map(width)).toEqual([62.5, 31.25]);
    expect(rows("Security").map(width)).toEqual([25]);
  });

  it("leads to each kind of work", () => {
    render(<AskedForNow found={found()} />);
    const links = within(screen.getByRole("navigation", { name: "Kinds of work" })).getAllByRole("link");
    for (const link of links) {
      const id = link.getAttribute("href")!.slice(1);
      expect(document.getElementById(id)?.textContent).toBe(link.textContent);
    }
    expect(links).toHaveLength(2);
  });

  it("leaves out what too few ads say", () => {
    render(<AskedForNow found={found({ all: asked("all", "All of them", { years: null, pay: null }) })} />);
    expect(within(screen.getByRole("list", { name: "In short" })).getAllByRole("listitem")).toHaveLength(1);
    const security = screen.getByRole("region", { name: "Security" });
    expect(within(security).queryByText("Pay before tax")).toBeNull();
    expect(within(security).queryByText("Experience")).toBeNull();
  });
});
