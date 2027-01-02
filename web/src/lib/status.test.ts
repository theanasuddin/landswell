import { describe, expect, it } from "vitest";

import { dayWords, headline, inAll, percent, type Service } from "./status";

const service = (key: Service["key"], name: string, state: Service["state"], shares: (number | null)[] = []): Service => ({
  key,
  name,
  state,
  says: "",
  worked_at: null,
  back_at: null,
  since: null,
  days: shares.map((share, index) => ({ day: `2027-01-0${index + 1}`, share })),
});

describe("the line on top", () => {
  it("names what's out before what works in part", () => {
    const fine = service("scheduler", "The scheduler", "fine");
    const boards = service("boards", "Employers' job boards", "partly");
    expect(headline([fine]).title).toBe("Everything works");
    expect(headline([fine, boards]).about).toBe("Employers' job boards: only in part.");
    const out = headline([boards, service("emails", "Emails", "out"), service("sign_in", "Signing in", "out")]);
    expect(out).toEqual({ state: "out", title: "Not everything works right now", about: "Emails and signing in: out." });
  });
});

describe("the days", () => {
  it("never rounds up to all the time", () => {
    expect(percent(0.9999)).toBe("99%");
    expect(percent(1)).toBe("100%");
  });

  it("counts only the days that we know of", () => {
    expect(inAll(service("emails", "Emails", "fine", [null, null]))).toBeNull();
    expect(inAll(service("emails", "Emails", "fine", [null, 1]))).toBe("100% of the time today");
    expect(inAll(service("emails", "Emails", "fine", [null, 1, 0.5]))).toBe("75% of the time in 2 days");
  });

  it("says what a day was like", () => {
    expect(dayWords({ day: "2027-01-14", share: 0.5 })).toBe("14 January: worked 50% of the time");
    expect(dayWords({ day: "2027-01-14", share: 1 })).toBe("14 January: worked all the time");
    expect(dayWords({ day: "2027-01-14", share: 0 })).toBe("14 January: out");
  });
});
