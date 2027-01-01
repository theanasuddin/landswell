import { describe, expect, it } from "vitest";

import type { FormField, WrittenText } from "@/lib/api/client";

import { asInput, canBeWritten, isOpen, isWanted, looksLikeAForm, papersIn } from "./forms";

const field = (changes: Partial<FormField> = {}): FormField => ({
  question: "Why us?", part: "write", kind: "long", required: null, max_chars: null, options: [], why: null, yours: null, added: false, ...changes,
});

it("tells a form from a question", () => {
  expect(looksLikeAForm("  Why us?\n\n ")).toBe(false);
  expect(looksLikeAForm("Why us?\nWhy now?")).toBe(true);
  expect(looksLikeAForm("why ".repeat(300))).toBe(true);
});

describe("what gets picked at first", () => {
  it("is what the form insists on, and what takes more than a line", () => {
    expect(isWanted(field({ required: true, kind: "line" }))).toBe(true);
    expect(isWanted(field())).toBe(true);
    expect(isWanted(field({ kind: "line" }))).toBe(false);
    expect(isWanted(field({ required: false }))).toBe(false);
  });

  it("isn't what's only for them, what's there already, or whatever else they'd like to say", () => {
    expect(isWanted(field({ part: "you", required: true }))).toBe(false);
    expect(isWanted(field({ added: true }))).toBe(false);
    expect(isWanted(field({ question: "Anything else we should know?" }))).toBe(false);
    expect(isWanted(field({ question: "Lisätietoja" }))).toBe(false);
  });
});

it("leaves choices and details out of the questions", () => {
  expect((["write", "you", "pick", "details"] as const).map((part) => isOpen(field({ part })))).toEqual([true, true, false, false]);
  expect(isOpen(field({ added: true }))).toBe(false);
});

it("says which papers a form takes", () => {
  expect(papersIn({ cv: null, letter: null, files: [] })).toBeNull();
  expect(papersIn({ cv: "required", letter: null, files: [] })).toBe("a CV");
  expect(papersIn({ cv: "required", letter: "optional", files: ["Portfolio"] })).toBe(
    "a CV, a cover letter (optional) and “Portfolio”",
  );
});

it("sends what they made of a question", () => {
  expect(asInput({ question: "  Why us? ", room: "" })).toEqual({ question: "Why us?", max_chars: null });
  expect(asInput({ question: "Why us?", room: "600" }).max_chars).toBe(600);
  expect(asInput({ question: "Why us?", room: "3" }).max_chars).toBe(20);
  expect(asInput({ question: "y".repeat(1_200), room: "90000" })).toEqual({ question: "y".repeat(1_000), max_chars: 10_000 });
});

it("knows which questions a model can answer by itself", () => {
  const text = { body: "", only_you: null, asks: null, earlier: null, status: "draft" } as WrittenText;
  expect(canBeWritten(text)).toBe(true);
  const earlier = { question: "Pay?", body: "4,800", company: "Tulva", at: "2026-12-01T10:00:00Z" };
  for (const changes of [{ body: "Yes." }, { only_you: "Pay." }, { asks: "Which one?" }, { earlier }, { status: "writing" as const }]) {
    expect(canBeWritten({ ...text, ...changes })).toBe(false);
  }
});
