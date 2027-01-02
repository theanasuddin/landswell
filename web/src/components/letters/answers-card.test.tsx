import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ApplicationDetail, FormField, JobForm, WrittenText, WrittenTexts } from "@/lib/api/client";
import type { Story } from "@/lib/stories";

import { AnswersCard } from "./answers-card";

type Call = [body: unknown, options?: { onSuccess?: (text: WrittenText) => void }];
const action = () => ({ mutate: vi.fn<(...call: Call) => void>(), reset: vi.fn(), isPending: false, error: null });
const add = action();
const write = action();
const actions = {
  edit: action(), decide: action(), correct: action(), sayAgain: action(), goBack: action(), approve: action(), remove: action(),
};
const addAll = { ...action(), mutate: vi.fn<(body: unknown, options?: { onSuccess?: (texts: WrittenTexts) => void }) => void>() };
const answerAll = { mutate: vi.fn<(ids: string[]) => void>() };
const readForm = { ...action(), mutate: vi.fn<(text: string) => void>(), data: undefined as JobForm["form"] | undefined };
const stop = vi.fn<(id: string) => void>();
let found: JobForm | undefined;
let answering: { ids: string[]; error: Error | null };
const keep = vi.fn<(story: Story) => Promise<void>>();
let texts: WrittenTexts;
const inDemo = vi.fn(() => false);
vi.mock("@/components/demo/use-in-demo", () => ({ useInDemo: () => inDemo() }));
vi.mock("@/lib/api/models", () => ({ useModelChoices: () => ({}) }));
vi.mock("@/lib/api/stories", () => ({
  useAddStory: () => ({ mutateAsync: (story: Story) => keep(story), isPending: false, error: null }),
}));
vi.mock("@/lib/api/forms", () => ({
  useJobForm: (_id: string, enabled: boolean) => ({ data: enabled ? found : undefined }),
  useReadForm: () => readForm,
  useAddQuestions: () => addAll,
  useAnswerAll: () => answerAll,
  useAnswering: () => answering,
  stopAnswering: (id: string) => stop(id),
}));
vi.mock("@/lib/api/texts", () => ({
  useTexts: () => ({ data: texts }),
  useAddQuestion: () => add,
  useWriteAnswer: () => write,
  useText: () => actions,
}));

const question = (changes: Partial<WrittenText> = {}): WrittenText => ({
  id: "a", kind: "answer", email: null, around: null, question: "Why us?", max_chars: null, only_you: null, asks: null, story: null, earlier: null,
  own_words: null, length: "usual", status: "draft", body: "", whole: "", lines: [], words: 0, chars: 0, checked: true, language: "en", in_doubt: 0,
  could_be_plainer: 0, misspelt: 0, advice: [], steps: [], made_by: null, problem: null, retry_at: null, before: null, tone: null, opens: null,
  approved_at: null, updated_at: "2026-12-22T10:00:00Z", ...changes,
});

const show = (answers: WrittenText[] = [], changes: Partial<WrittenTexts> = {}, stage = "saved") => {
  texts = {
    letter: null, better_writer: false, answers, emails: [], emails_left: 12, emails_a_day: 12, can_write: true, letters_left: 8, letters_a_day: 8, answers_left: 12, answers_a_day: 12,
    suits: { tone: "plain", why: "It suits most ads." }, usual_tone: "plain", has_own_tone: false,
    wishes: { say: [], pay: null, start: null, by_hand: null, most_pages: null, length: "usual" },
    worth_saying: [], recorded_answers: [],
    ...changes,
  };
  render(<AnswersCard application={{ id: "b", stage, job: { company: { name: "Kuura Oy" } } } as ApplicationDetail} />);
};
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const type = (label: string | RegExp, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });

/** What was sent last, a moment after the press. */
const sent = (mutate: typeof write.mutate) => waitFor(() => expect(mutate).toHaveBeenCalled()).then(() => mutate.mock.lastCall![0]);

const field = (asked: string, changes: Partial<FormField> = {}): FormField => ({
  question: asked, part: "write", kind: "long", required: true, max_chars: null, options: [], why: null, yours: null, added: false, ...changes,
});
const fields = [
  field("Why us?", { max_chars: 600 }),
  field("What did you make fast?"),
  field("What would you like to earn?", { part: "you", kind: "line", why: "Only you know what you'd like to earn." }),
  field("Email", { part: "details", kind: "line", yours: "mira@example.com" }),
  field("May you work in Finland?", { part: "pick", kind: "choice", options: ["Yes", "No"] }),
];
const theirs = (changes: Partial<NonNullable<JobForm["form"]>> = {}): JobForm => ({
  board: "Greenhouse", url: "https://kuura.example/jobs/1", problem: null, read_at: "2027-01-01T10:00:00Z",
  form: { fields, cv: "required", letter: "optional", files: [], by_hand: null, ...changes },
});

beforeEach(() => {
  [add, write, ...Object.values(actions)].forEach(({ mutate }) => mutate.mockReset());
  [addAll, answerAll, readForm].forEach(({ mutate }) => mutate.mockReset());
  stop.mockReset();
  found = undefined;
  answering = { ids: [], error: null };
  readForm.data = undefined;
  keep.mockReset();
  keep.mockResolvedValue();
});
afterEach(cleanup);

describe("AnswersCard", () => {
  it("has a question answered as soon as it's there", () => {
    show();
    type(/^A question from the form/, "  Why us? ");
    type(/^Room for the answer/, "300");
    press("Answer it");
    expect(add.mutate.mock.lastCall?.[0]).toEqual({ question: "Why us?", max_chars: 300 });
    add.mutate.mock.lastCall?.[1]?.onSuccess?.(question());
    expect(write.mutate.mock.lastCall?.[0]).toEqual({ id: "a", own_words: null });
  });

  it("asks no model in the demo, where they type the answer themselves", async () => {
    inDemo.mockReturnValue(true);
    show([question()]);
    type(/^A question from the form/, "Why us?");
    press("Add it");
    add.mutate.mock.lastCall?.[1]?.onSuccess?.(question());
    expect(write.mutate).not.toHaveBeenCalled();
    type("Your answer", "I like boats.");
    press("Save");
    expect(await sent(actions.edit.mutate)).toBe("I like boats.");
    inDemo.mockReturnValue(false);
  });

  describe("with recordings in the demo", () => {
    const fast = { question: "What did you make fast?", chars: 240, own_words: null };
    const why = { question: "Why us?", chars: 300, own_words: "I like boats." };
    beforeEach(() => void inDemo.mockReturnValue(true));
    afterEach(() => void inDemo.mockReturnValue(false));

    it("shows how a model wrote an answer, and what it was told first", async () => {
      show([question()], { recorded_answers: [why, fast] });
      expect(screen.getByText("I like boats.").tagName).toBe("BLOCKQUOTE");
      expect(screen.getByLabelText("Or type one yourself")).toBeTruthy();
      press("Watch it being written");
      expect(await sent(write.mutate)).toEqual({ id: "a", own_words: null });
    });

    it("plays them one after the other for the questions of a form", () => {
      found = theirs();
      show([], { recorded_answers: [why, fast] });
      expect(screen.getByText(/^The demo asks no models, so you.ll watch recordings/)).toBeTruthy();
      press("Answer 2 questions");
      const added = [question(), question({ id: "c", question: "What did you make fast?" }), question({ id: "d", question: "And now?" })];
      addAll.mutate.mock.lastCall?.[1]?.onSuccess?.({ ...texts, answers: added });
      expect(answerAll.mutate.mock.lastCall?.[0]).toEqual(["a", "c"]);
    });

    it("has nothing to show when the answer needs more room", () => {
      found = theirs({ fields: [field("Why us?", { max_chars: 100 })] });
      show([question({ max_chars: 100 })], { recorded_answers: [why] });
      expect(screen.queryByRole("button", { name: "Watch it being written" })).toBeNull();
      expect(screen.getByRole("button", { name: "Add 1 question" })).toBeTruthy();
    });
  });

  it("leaves the ones to them that only they can answer, or have answered before", () => {
    show();
    const earlier = { question: "Salary?", body: "4,800 euros.", company: "Tulva", at: "2026-12-01T10:00:00Z" };
    for (const text of [
      question({ only_you: "Only you know." }),
      question({ asks: "What was it about?" }),
      question({ earlier }),
      question({ body: "Yes." }),
    ]) {
      type(/^A question from the form/, "Why us?");
      press("Answer it");
      add.mutate.mock.lastCall?.[1]?.onSuccess?.(text);
    }
    expect(write.mutate).not.toHaveBeenCalled();
  });

  it("takes their word for what only they can know", async () => {
    const earlier = { question: "Salary?", body: "4,800 euros.", company: "Tulva", at: "2026-12-01T10:00:00Z" };
    show([question({ only_you: "Only you know what you'd like to earn.", earlier })]);
    expect(screen.getByText("Only you know what you'd like to earn.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Write an answer" })).toBeNull();
    press("Start from this");
    press("Save");
    expect(await sent(actions.edit.mutate)).toBe("4,800 euros.");
  });

  it("asks back when the profile doesn't have it, and builds on what they say", async () => {
    show([question({ asks: "What did you disagree about?" })]);
    expect(screen.getByText("What did you disagree about?")).toBeTruthy();
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Write an answer" }).disabled).toBe(true);
    type("What would you say?", "About dbt.");
    press("Use my words as they are");
    expect(await sent(actions.edit.mutate)).toBe("About dbt.");
    press("Write an answer");
    expect(await sent(write.mutate)).toEqual({ id: "a", own_words: "About dbt." });
    // It's about nothing that other employers ask, so there's no word of keeping it.
    expect(screen.queryByRole("checkbox")).toBeNull();
  });

  it("keeps what they tell for the next employer who asks, when they want that", async () => {
    show([question({ asks: "What went wrong?", story: "mistake" })]);
    expect(screen.queryByRole("checkbox")).toBeNull();
    type("What would you say?", " I released on a Friday. ");
    const box = () => screen.getByRole("checkbox", { name: /^Keep it on my profile, for the next employer who asks/ });
    press("Write an answer");
    expect(await sent(write.mutate)).toEqual({ id: "a", own_words: "I released on a Friday." });
    expect(keep).not.toHaveBeenCalled();

    write.mutate.mockReset();
    fireEvent.click(box());
    press("Write an answer");
    await sent(write.mutate);
    expect(keep).toHaveBeenCalledExactlyOnceWith({ topic: "mistake", text: "I released on a Friday." });

    // When that fails, nothing else happens either.
    write.mutate.mockReset();
    keep.mockRejectedValue(new Error("offline"));
    press("Write an answer");
    await waitFor(() => expect(keep).toHaveBeenCalledTimes(2));
    expect(write.mutate).not.toHaveBeenCalled();
  });

  it("still takes their own answers when today's are used up", async () => {
    show([question()], { answers_left: 0 });
    expect(screen.getByText(/You've had today's 12 answers/)).toBeTruthy();
    type("Your answer", "Because of the ferries.");
    press("Save");
    expect(await sent(actions.edit.mutate)).toBe("Because of the ferries.");
  });

  it("doesn't ask for more questions once the application is sent", () => {
    show([], {}, "applied");
    expect(screen.queryByLabelText(/^A question from the form/)).toBeNull();
    press("Add a question");
    expect(screen.getByLabelText(/^A question from the form/)).toBeTruthy();
  });
});

describe("a whole form", () => {
  it("shows what the employer asks, and has the picked questions answered one after the other", () => {
    found = theirs();
    show();
    expect(screen.getByRole("heading", { name: "What Kuura Oy asks" })).toBeTruthy();
    expect(screen.getByText("It takes a CV and a cover letter (optional).")).toBeTruthy();
    expect(screen.getByRole<HTMLInputElement>("checkbox", { name: /^What would you like to earn/ }).checked).toBe(false);
    // Their details are there to copy, and the box for one more question is a press away.
    expect(screen.getByText("mira@example.com")).toBeTruthy();
    expect(screen.queryByLabelText(/^A question from the form/)).toBeNull();

    press("Change: What did you make fast?");
    type("The question", "What did you make faster?");
    type(/^Room for the answer/, "300");
    press("Answer 2 questions");
    expect(addAll.mutate.mock.lastCall?.[0]).toEqual([
      { question: "Why us?", max_chars: 600 },
      { question: "What did you make faster?", max_chars: 300 },
    ]);
    const answers = [
      question({ id: "old" }),
      question({ id: "one" }),
      question({ id: "two", question: "What did you make faster?", asks: "Which one?" }),
    ];
    addAll.mutate.mock.lastCall?.[1]?.onSuccess?.({ ...texts, answers: answers.slice(1) });
    // The second one waits for what only they can tell.
    expect(answerAll.mutate).toHaveBeenCalledExactlyOnceWith(["one"]);
  });

  it("only keeps the questions when they pick those that only they can answer", () => {
    found = theirs();
    show();
    for (const name of [/^Why us/, /^What did you make/, /^What would you like/]) fireEvent.click(screen.getByRole("checkbox", { name }));
    press("Add 1 question");
    addAll.mutate.mock.lastCall?.[1]?.onSuccess?.({ ...texts, answers: [question({ question: "What would you like to earn?", only_you: "Only you know." })] });
    expect(answerAll.mutate).not.toHaveBeenCalled();
  });

  it("asks no model when the employer wants their own words", () => {
    found = theirs({ by_hand: "Please write this without AI." });
    show([question()]);
    expect(screen.getByText(/“Please write this without AI.” So write these answers yourself/)).toBeTruthy();
    expect(screen.getByLabelText("Your answer")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Write an answer" })).toBeNull();
    press("Add 2 questions");
    addAll.mutate.mock.lastCall?.[1]?.onSuccess?.({ ...texts, answers: [question()] });
    expect(answerAll.mutate).not.toHaveBeenCalled();
  });

  it("says how many answers are left when they pick more", () => {
    found = theirs();
    show([], { answers_left: 1 });
    expect(screen.getByText("You have 1 answer left today. The other questions wait here.")).toBeTruthy();
    press("Answer 2 questions");
    addAll.mutate.mock.lastCall?.[1]?.onSuccess?.({ ...texts, answers: [question({ id: "one" }), question({ id: "two", question: "What did you make fast?" })] });
    expect(answerAll.mutate).toHaveBeenCalledExactlyOnceWith(["one"]);
  });

  it("puts the rest of the form away once they've begun", () => {
    found = theirs({ fields: [{ ...fields[0], added: true }, ...fields.slice(1)] });
    show([question()]);
    expect(screen.getByText("What else Kuura Oy asks (2)")).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "What Kuura Oy asks" })).toBeNull();
  });

  it("says so when a form wants nothing in writing, or can't be read", () => {
    found = theirs({ fields: fields.slice(3), letter: null });
    show();
    expect(screen.getByRole("heading", { name: "Kuura Oy asks for nothing in writing" })).toBeTruthy();
    cleanup();
    found = { ...theirs(), form: null, problem: "Greenhouse didn't answer." };
    show();
    expect(screen.getByText(/^We couldn't read their form on/)).toBeTruthy();
    expect(screen.getByLabelText(/^A question from the form/)).toBeTruthy();
  });

  it("finds the questions in what they paste", () => {
    show();
    type(/^A question from the form/, "Why us?\nMax 600 characters\nYour city\nSelect");
    expect(screen.queryByLabelText(/^Room for the answer/)).toBeNull();
    press("Find the questions");
    expect(readForm.mutate).toHaveBeenCalledExactlyOnceWith("Why us?\nMax 600 characters\nYour city\nSelect");
    expect(add.mutate).not.toHaveBeenCalled();
    cleanup();

    readForm.data = { fields: [fields[0], fields[4]], cv: null, letter: null, files: [], by_hand: null };
    show();
    // What looked like a choice may be a box to write in.
    press("I can write here");
    press("Answer 2 questions");
    expect(addAll.mutate.mock.lastCall?.[0]).toHaveLength(2);
    press("Back to the text");
    expect(readForm.reset).toHaveBeenCalled();
  });

  it("tells them when there's no question in it", () => {
    readForm.data = { fields: [], cv: null, letter: null, files: [], by_hand: null };
    show();
    expect(screen.getByText(/^We found no question in there/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^Answer/ })).toBeNull();
  });

  it("shows how far it is, and stops when they want that", () => {
    answering = { ids: ["a", "b", "c"], error: null };
    show([question({ asks: "Which?" }), question({ id: "b", asks: "Which one?" }), question({ id: "c", question: "Why now?" })]);
    expect(screen.getByText(/^Answering question 2 of 3/)).toBeTruthy();
    expect(screen.getByText("This one waits for its turn.")).toBeTruthy();
    // Only the two that have had theirs take words of their own now.
    expect(screen.getAllByLabelText(/^What would you say/)).toHaveLength(2);
    press("Stop after this one");
    expect(stop).toHaveBeenCalledExactlyOnceWith("b");
    expect(screen.getByText("This one still gets finished.")).toBeTruthy();
  });

  it("offers to go on with what's left, and says what went wrong", () => {
    answering = { ids: [], error: new Error("No connection.") };
    show([question(), question({ id: "b" }), question({ id: "c", only_you: "Only you know." })]);
    press("Answer the 2 that are left");
    expect(answerAll.mutate).toHaveBeenCalledExactlyOnceWith(["a", "b"]);
    expect(screen.getByRole("alert")).toBeTruthy();
  });
});
