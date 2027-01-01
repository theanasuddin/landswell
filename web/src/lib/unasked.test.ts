import { describe, expect, it } from "vitest";

import { askedFor } from "./packs";
import { aPack } from "./attachments.fixture";
import { placeLabel } from "./jobs";
import { openLabel } from "./letters";
import { asInput, openApplicationHref, whoSays } from "./unasked";
import { toneHint } from "./writing";

describe("an open application", () => {
  it("is sent without what's empty, and not without a kind of work", () => {
    expect(asInput({ role: null, title: "Analyst", location: "" })).toBeNull();
    expect(asInput({ role: "analytics", title: " ", location: " Tampere " })).toEqual({
      role: "analytics", title: null, location: "Tampere",
    });
  });

  it("has a page that knows whom it's to", () => {
    expect(openApplicationHref()).toBe("/applications/open");
    expect(openApplicationHref("Tuuli & Meri Oy")).toBe("/applications/open?to=Tuuli+%26+Meri+Oy");
  });

  it("says whose ads tell what's asked for", () => {
    expect(whoSays({ by: "them", ads: 1 })).toMatch(/^From an ad of theirs/);
    expect(whoSays({ by: "them", ads: 3 })).toMatch(/^From 3 ads of theirs/);
    expect(whoSays({ by: "others", ads: 40 })).toMatch(/^From 40 open jobs of this kind, as they have no such ad here\./);
  });

  it("misses no place", () => {
    const nowhere = { cities: [], countries: [], location_scope: "unknown" as const, location_text: null, work_mode: null };
    expect(placeLabel(nowhere)).toBe("Location not given");
    expect(placeLabel({ ...nowhere, unasked: true })).toBe("");
  });

  it("never speaks of an ad", () => {
    expect(askedFor(aPack(), true)).toBe("Nobody has asked for anything, and a letter and a CV are what employers expect.");
    expect(openLabel({ in_doubt: 2, could_be_plainer: 0, misspelt: 0 }, true)).toBe(
      "2 sentences say more than your profile or what's known about them.",
    );
    const suits = { tone: "formal" as const, why: "A public employer reads it." };
    expect(toneHint({ suits }, "formal", true)).toBe("It suits them. A public employer reads it.");
    expect(toneHint({ suits }, "warm", true)).toBe("Formal would suit them. A public employer reads it.");
  });
});
