import { describe, expect, it } from "vitest";

import type { Pack, ProjectToPick } from "@/lib/api/client";

import { aPack } from "./attachments.fixture";
import { askedOf, begun, newPerson, onProfile, wrongWith } from "./sheets";

const STARTS = [{ title: "Research plan", headings: ["Background", "Timetable"] }, { title: "Short bio", headings: [] }];
const item = (key: string, name: string): ProjectToPick => ({
  key, name, kind: "project", about: "", when: "2024", points: [], tools: [],
});

describe("a new text", () => {
  it("has the headings that employers know", () => {
    expect(begun("research plan ", STARTS)).toEqual({
      kind: "statement",
      parts: [{ heading: "Background", text: "" }, { heading: "Timetable", text: "" }],
    });
    const empty = { kind: "statement", parts: [{ heading: null, text: "" }] };
    expect(begun("Short bio", STARTS)).toEqual(empty);
    expect(begun("Why I teach", STARTS)).toEqual(empty);
  });

  it("has what they wrote already", () => {
    const parts = [{ heading: null, text: "I like buses." }];
    expect(begun("Research plan", STARTS, "I like buses.")).toEqual({ kind: "statement", parts });
  });
});

it("finds a project by its key, or else by its name", () => {
  const items = [item("a", "Bus map"), item("b", "Feed"), item("c", "Feed")];
  const chosen = (key: string, name: string) => ({ key, name, about: "", left_out: [], tools: [] });
  expect(onProfile(chosen("a", "Another name"), items)?.key).toBe("a");
  // A new date on the profile gives it another key.
  expect(onProfile(chosen("x", "bus map"), items)?.key).toBe("a");
  // Which of the two?
  expect(onProfile(chosen("x", "Feed"), items)).toBeUndefined();
});

it("says what's wrong with someone on the list", () => {
  expect(wrongWith({ ...newPerson(), name: " ", email: "anna(at)example.com", phone: "ask me" })).toEqual({
    name: "Say who it is.",
    email: "Write it like name@example.com.",
    phone: "Write it with digits, such as +358 40 123 4567.",
  });
  expect(wrongWith({ ...newPerson(), name: "Anna", email: "anna@example.com", phone: "+358 40 123 4567" })).toEqual({});
  expect(wrongWith({ ...newPerson(), name: "Anna" })).toEqual({});
});

it("knows which line of the ad is about it", () => {
  const ask = (what: Pack["asked"][number]["what"], named: string) =>
    ({ what, named, line: `${named}, please.`, optional: false, most_pages: 2, is_there: false });
  const pack = aPack({ asked: [ask("reference", "References"), ask("statement", "Research plan")] });
  expect(askedOf({ kind: "statement", title: "Research plan" }, pack)?.line).toBe("Research plan, please.");
  expect(askedOf({ kind: "statement", title: "Short bio" }, pack)).toBeUndefined();
  expect(askedOf({ kind: "references", title: null }, pack)?.line).toBe("References, please.");
  expect(askedOf({ kind: "projects", title: null }, undefined)).toBeUndefined();
});
