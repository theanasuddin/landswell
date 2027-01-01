import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { KnownEmployer } from "@/lib/api/client";
import { KNOWN, noteOf, TALK } from "@/lib/known-employers.fixture";

import { EmployerCard } from "./employer-card";
import { EmployerView } from "./employer-view";
import { KnownLine } from "./known-line";

const { known, inDemo, readUp, say, add, remove, strike, adding } = vi.hoisted(() => ({
  known: vi.fn<() => object | undefined>(),
  inDemo: vi.fn(() => false),
  readUp: vi.fn(),
  say: vi.fn(),
  add: vi.fn(),
  remove: vi.fn(),
  strike: vi.fn(),
  adding: vi.fn(() => ({})),
}));
const action = vi.hoisted(() => (mutate: unknown, more: object = {}) => ({
  mutate, reset: vi.fn(), isPending: false, error: null, variables: undefined, ...more,
}));
vi.mock("@/components/demo/use-in-demo", () => ({ useInDemo: inDemo }));
vi.mock("@/lib/api/employers", () => ({
  useEmployer: () => ({ data: known(), isPending: false, error: null }),
  useEmployerJobs: () => ({ data: { items: [] } }),
  useReadUp: () => action(readUp),
  useSaveOwnWords: () => action(say),
  useAddSource: () => action(add, adding()),
  useRemoveSource: () => action(remove),
  useStrikeNote: () => action(strike),
}));
vi.mock("@/lib/api/outreach", () => ({
  usePeople: () => ({ data: [], error: null }),
  useSavePerson: () => action(vi.fn()),
  useForgetPerson: () => action(vi.fn()),
}));

function show(changes: Partial<KnownEmployer> = {}) {
  known.mockReturnValue({ ...KNOWN, ...changes });
  render(<EmployerView employerKey="kaarnavene" />);
}
const button = (name: string | RegExp) => screen.queryByRole("button", { name });
const company = { id: null, slug: null, key: "kaarnavene", name: "Kaarnavene", website: null };

beforeEach(() => {
  for (const mock of [readUp, say, add, remove, strike]) mock.mockReset();
  adding.mockReturnValue({});
  inDemo.mockReturnValue(false);
});
afterEach(cleanup);

describe("EmployerView", () => {
  it("shows each note with its source and the words behind it", () => {
    show();
    const [first] = screen.getAllByRole("listitem");
    expect(within(first!).getByRole("link", { name: /^kaarnavene.fi/ }).getAttribute("href")).toBe("https://kaarnavene.fi/about");
    expect(screen.queryByText(/words a/)).toBeNull();
    fireEvent.click(within(first!).getByRole("button", { name: "Their words" }));
    expect(screen.getByText(/words a/)).toBeTruthy();
    // What the register says stands below the name.
    expect(screen.queryByText("Note r.")).toBeNull();
    expect(screen.getByText("Computer programming activities")).toBeTruthy();
    expect(screen.getByText("only you see it")).toBeTruthy();
  });

  it("crosses a note out and brings it back", () => {
    show({ notes: [noteOf("a"), noteOf("b", { struck: true })] });
    fireEvent.click(button("Cross out: Note a.")!);
    fireEvent.click(button("Bring back: Note b.")!);
    expect(strike.mock.calls).toEqual([[{ id: "a", struck: true }], [{ id: "b", struck: false }]]);
  });

  it("begins with a button when nobody has read up on them", () => {
    show({ notes: [], sources: [], read_at: null, steps: [], registered: null });
    fireEvent.click(button("Read up on them")!);
    expect(readUp).toHaveBeenCalledOnce();
  });

  it("says when today's share is used up", () => {
    show({ readings_left: 0 });
    expect(button("Read up again")).toHaveProperty("disabled", true);
    expect(screen.getByText(/^That's all the reading up for today/)).toBeTruthy();
  });

  it("shows the steps while an agent reads, and no button", () => {
    show({ being_read: true, notes: [], steps: [{ kind: "open", title: "Opening kaarnavene.fi", status: "working", found: null, made_by: null }] });
    expect(screen.getByText("Opening kaarnavene.fi")).toBeTruthy();
    expect(button(/^Read up/)).toBeNull();
  });

  it("says why nothing came of it", () => {
    show({ notes: [], read_at: null, problem: "Every model is busy at the moment." });
    expect(screen.getByText("Every model is busy at the moment.")).toBeTruthy();
    expect(button("Read up on them")).toBeTruthy();
  });

  it("warns of a bankruptcy", () => {
    show({ registered: { ...KNOWN.registered!, trouble: "bankruptcy" } });
    expect(screen.getByText(/declared bankrupt/)).toBeTruthy();
  });

  it("keeps what they know themselves", () => {
    show({ own_words: "They sail." });
    const box = screen.getByRole("textbox", { name: "What you know about them" });
    expect(button("Save")).toHaveProperty("disabled", true);
    fireEvent.change(box, { target: { value: " They sail a lot. " } });
    fireEvent.click(button("Save")!);
    expect(say.mock.calls[0]![0]).toBe("They sail a lot.");
    fireEvent.click(button("Discard")!);
    expect(box).toHaveProperty("value", "They sail.");
  });

  it("takes links and files, and lets them go again", () => {
    show();
    fireEvent.change(screen.getByRole("textbox", { name: "Add a link" }), { target: { value: " kaarnavene.fi/blog " } });
    fireEvent.click(button("Add")!);
    const input = document.querySelector<HTMLInputElement>('input[type="file"]')!;
    const file = new File(["A talk"], "talk.txt");
    fireEvent.change(input, { target: { files: [file] } });
    expect(add.mock.calls.map(([source]) => source)).toEqual(["kaarnavene.fi/blog", file]);

    fireEvent.click(button(`Remove ${TALK.title}`)!);
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Remove" }));
    expect(remove.mock.calls[0]![0]).toBe(TALK.id);
  });

  it("doesn't send a file that's too large", () => {
    show();
    const file = new File(["A talk"], "talk.pdf");
    Object.defineProperty(file, "size", { value: 4_000_001 });
    fireEvent.change(document.querySelector<HTMLInputElement>('input[type="file"]')!, { target: { files: [file] } });
    expect(add).not.toHaveBeenCalled();
    expect(screen.getByText(/over 4 MB/)).toBeTruthy();
  });

  it("offers no reading in the demo, and no links to what's made up", () => {
    inDemo.mockReturnValue(true);
    show({ key: "kaarnavene-labs", made_up: true, registered: null });
    expect(screen.getByText(/is made up, and so are these notes/)).toBeTruthy();
    expect(button(/^Read up/)).toBeNull();
    expect(button("Add")).toBeNull();
    expect(screen.queryByRole("link", { name: /kaarnavene\.fi/ })).toBeNull();
    // Words of one's own need no model.
    expect(button("Save")).toBeTruthy();
  });
});

describe("EmployerCard", () => {
  it("has the gist, and the way to the rest", () => {
    known.mockReturnValue(KNOWN);
    render(<EmployerCard company={company} />);
    expect(screen.getAllByRole("listitem").map((item) => item.textContent)).toEqual(["Note a.", "Note c.", "Note b."]);
    expect(screen.getByRole("link", { name: /^See it all/ }).getAttribute("href")).toBe("/employers/kaarnavene");
  });

  it("says that nothing is known", () => {
    known.mockReturnValue({ ...KNOWN, notes: [], registered: null });
    render(<EmployerCard company={company} />);
    expect(screen.getByText(/^Nothing is known about them yet/)).toBeTruthy();
  });
});

describe("KnownLine", () => {
  const line = (changes: Partial<KnownEmployer>) => {
    known.mockReturnValue({ ...KNOWN, ...changes });
    render(<KnownLine company={company} />);
    return screen.getByText(/Kaarnavene/).textContent;
  };

  it("counts what a letter can use", () => {
    expect(line({})).toBe("Apart from the ad, the draft can use 3 notes about Kaarnavene. See what's known");
  });

  it("minds their own words", () => {
    expect(line({ notes: [noteOf("a")], own_words: "They sail." })).toMatch(/can use 1 note and what you wrote about/);
  });

  it("leads to the page when there's nothing, or when an agent is at it", () => {
    expect(line({ notes: [] })).toBe("All the draft knows about Kaarnavene is the ad. Find out more about them");
    cleanup();
    expect(line({ notes: [], being_read: true })).toMatch(/^An agent is reading up on Kaarnavene right now/);
  });
});
