import { describe, expect, it } from "vitest";

import { bestNotes, fromTheAd, notesByTopic, registerPhrase, troubleOf, usableNotes, whenSaid } from "./known-employers";
import { KNOWN, noteOf } from "./known-employers.fixture";

const ids = (notes: { id: string }[]) => notes.map(({ id }) => id).join("");

describe("what's known about an employer", () => {
  it("is sorted by what it's about, without empty headings", () => {
    const topics = notesByTopic([noteOf("n", { about: "news" }), noteOf("d"), noteOf("e")]);
    expect(topics.map(({ name, notes }) => [name, ids(notes)])).toEqual([
      ["What they do", "de"],
      ["What's new", "n"],
    ]);
  });

  it("goes into letters, but not what's crossed out or what the register says", () => {
    expect(ids(usableNotes(KNOWN))).toBe("abc");
    const notes = KNOWN.notes.map((note) => (note.id === "a" ? { ...note, struck: true } : note));
    expect(ids(usableNotes({ ...KNOWN, notes }))).toBe("bc");
  });

  it("shows one of each kind before a second one", () => {
    expect(ids(bestNotes(KNOWN, 2))).toBe("ac");
    expect(ids(bestNotes(KNOWN, 3))).toBe("acb");
    expect(bestNotes({ notes: [], sources: [] }, 3)).toEqual([]);
  });

  it("says when a page came out, or when it was read", () => {
    const read = { published_on: null, read_at: "2020-11-03T10:00:00Z" };
    expect(whenSaid(read)).toBe("read on 3 Nov 2020");
    expect(whenSaid({ ...read, published_on: "2020-10-01" })).toBe("published on 1 Oct 2020");
  });

  it("tells lines of the ad from notes", () => {
    const from = (where: string | null) => fromTheAd({ text: "", where });
    expect([from("Must have"), from(null), from("From kaarnavene.fi"), from("Your own notes")]).toEqual([true, true, false, false]);
  });

  it("warns of a company in trouble", () => {
    const registered = KNOWN.registered!;
    expect(troubleOf({ registered })).toBeNull();
    expect(troubleOf({ registered: { ...registered, trouble: "liquidation" } })).toMatch(/being wound up/);
  });

  it("names the company the way the register does when that's another name", () => {
    const registered = KNOWN.registered!;
    expect(registerPhrase(registered, "Kaarnavene")).toBe("In the business register since 2016 as Kaarnavene Oy");
    expect(registerPhrase({ ...registered, since: null }, "Kaarnavene Oy")).toBe("In the business register");
  });
});
