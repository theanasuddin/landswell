import { describe, expect, it } from "vitest";

import { countedAt, finnishSentence, payRange, share, whereFrom } from "./asked-for";

describe("what the public numbers say", () => {
  it("writes shares in whole percent", () => {
    expect(share(53, 195)).toBe("27%");
    expect(share(195, 195)).toBe("100%");
    expect(share(0, 195)).toBe("0%");
    expect(share(0, 0)).toBe("0%");
    expect(share(1, 400)).toBe("under 1%");
  });

  it("names a range only where there is one", () => {
    expect(payRange({ low: 5200, high: 6200, jobs: 56 })).toBe("€5,200 to €6,200");
    expect(payRange({ low: 5200, high: 5200, jobs: 6 })).toBe("€5,200");
  });

  it("counts jobs and employers", () => {
    expect(whereFrom({ jobs: 1204, employers: 25 })).toBe("1,204 open jobs at 25 employers");
    expect(whereFrom({ jobs: 1, employers: 1 })).toBe("1 open job at 1 employer");
  });

  it.each([
    [{ needed: 0, plus: 0, not_asked: 100 }, "None of them asks for it"],
    [{ needed: 32, plus: 0, not_asked: 68 }, "32% need it"],
    [{ needed: 0, plus: 9, not_asked: 91 }, "None needs it, and for 9% it's a plus"],
    [{ needed: 32, plus: 9, not_asked: 59 }, "32% need it, and for 9% it's a plus"],
  ])("says how many need Finnish: %o", (finnish, words) => {
    expect(finnishSentence({ finnish, jobs: 100 })).toBe(words);
  });

  it("tells the time on a clock in Helsinki", () => {
    expect(countedAt("2027-01-01T22:30:00Z")).toBe("2 January 2027 at 00:30");
    expect(countedAt("2027-07-01T09:05:00Z")).toBe("1 July 2027 at 12:05");
  });
});
