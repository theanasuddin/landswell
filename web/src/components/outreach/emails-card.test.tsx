import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ApplicationDetail, Contacts, EmailOffer, Person, WrittenText, WrittenTexts } from "@/lib/api/client";

import { EmailsCard } from "./emails-card";

type Options = { onSuccess?: (text: WrittenText) => void };
const hooks = vi.hoisted(() => ({
  begin: vi.fn(),
  address: vi.fn(),
  sent: vi.fn(),
  write: vi.fn(),
  save: vi.fn(),
  remove: vi.fn(),
  inDemo: vi.fn(() => false),
  search: vi.fn(() => ""),
  texts: vi.fn<() => unknown>(),
  contacts: vi.fn<() => unknown>(),
}));
const action = vi.hoisted(() => (mutate: unknown = vi.fn()) => ({
  mutate, reset: vi.fn(), isPending: false, error: null, variables: undefined,
}));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(hooks.search()) }));
vi.mock("@/components/demo/use-in-demo", () => ({ useInDemo: hooks.inDemo }));
vi.mock("@/lib/api/queries", () => ({ useMe: () => ({ data: { email: "mira@gmail.com" } }) }));
vi.mock("@/lib/api/outreach", () => ({
  useContacts: () => ({ data: hooks.contacts(), error: null, refetch: vi.fn() }),
  useBeginEmail: () => action(hooks.begin),
  useAddressEmail: () => action(hooks.address),
  useSentEmail: () => action(hooks.sent),
}));
vi.mock("@/lib/api/texts", () => ({
  useTexts: () => ({ data: hooks.texts() }),
  useWriteAnswer: () => action(hooks.write),
  useText: () => ({
    edit: action(), decide: action(), correct: action(), sayAgain: action(), goBack: action(), approve: action(),
    remove: action(hooks.remove),
  }),
}));
vi.mock("@/lib/api/attachments", () => ({
  usePack: () => ({
    data: {
      parts: [
        { key: "cv", name: "Mira-Lind-CV.pdf", chosen: true, ready: true },
        { key: "letter", name: "Mira-Lind-Cover-Letter.pdf", chosen: true, ready: false },
      ],
    },
  }),
  useDownloadPack: () => action(hooks.save),
}));
vi.mock("@/lib/api/undo", () => ({ useAddSkills: () => action(), useUndoOnProfile: () => action() }));

const NEEA: Person = {
  id: null, name: "Neea Turunen", role: "team lead", email: "neea@kaarnavene.example", phone: null, note: null,
  source: "ad", is_in_the_ad: true, takes_applications: false, wrote_at: null,
};
const PETRA: Person = { ...NEEA, name: "Petra Salo", role: null, email: null, source: "interview", is_in_the_ad: false };
const to = { name: NEEA.name, role: NEEA.role, email: NEEA.email, phone: null };
const offer = (purpose: EmailOffer["purpose"], more: Partial<EmailOffer> = {}): EmailOffer => ({
  purpose, why: null, for_a_model: false, to, ...more,
});
const NOTE = offer("note", { why: "You applied today, and the ad names Neea Turunen.", for_a_model: true });
const QUESTION = offer("question");
const application = { id: "a1", stage: "applied", job: { company: { key: "kaarnavene" } } } as ApplicationDetail;

function email(more: Partial<WrittenText> = {}, head: Partial<NonNullable<WrittenText["email"]>> = {}): WrittenText {
  const sentences = [{ text: "I applied today.", doubts: [], vouched: false, skills: [], habits: [], typos: [], kept: false, ad: [], profile: [] }];
  return {
    id: "e1", kind: "email", question: null, max_chars: null, only_you: null, asks: null, story: null, earlier: null,
    email: { purpose: "note", subject: "Backend Developer, Mira Lind", to, for_a_model: true, sent_at: null, ...head },
    around: null, own_words: null, length: "usual", status: "draft", body: "Dear Neea Turunen,\n\nI applied today.", whole: "Dear Neea Turunen,\n\nI applied today.",
    lines: [{ kind: "text", gap: false, sentences }], words: 6, chars: 38, checked: true, language: "en",
    in_doubt: 0, could_be_plainer: 0, misspelt: 0, advice: [], steps: [], made_by: null, problem: null, retry_at: null,
    before: null, tone: null, opens: null, approved_at: null, updated_at: "2026-12-22T10:00:00Z", ...more,
  };
}

function show(emails: WrittenText[] = [], contacts: Partial<Contacts> = {}, texts: Partial<WrittenTexts> = {}) {
  hooks.texts.mockReturnValue({ letter: null, answers: [], emails, can_write: true, emails_left: 12, emails_a_day: 12, ...texts });
  hooks.contacts.mockReturnValue({ people: [NEEA, PETRA], offers: [NOTE, QUESTION], questions: ["What does the work pay?"], ...contacts });
  return render(<EmailsCard application={application} />);
}
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const pick = (name: string) => fireEvent.click(screen.getByRole("radio", { name }));
const begun = () => hooks.begin.mock.lastCall![0] as object;

beforeEach(() => {
  vi.resetAllMocks();
  hooks.inDemo.mockReturnValue(false);
  hooks.search.mockReturnValue("");
  localStorage.clear();
});
afterEach(cleanup);

describe("a new email", () => {
  it("has a reason, and goes to whoever the ad names", () => {
    show();
    expect(screen.getByText(NOTE.why!)).toBeTruthy();
    press("Write it: A note after applying");
    expect(screen.getByRole<HTMLInputElement>("radio", { name: "Neea Turunen" }).checked).toBe(true);
    expect(screen.getByText("Team lead, neea@kaarnavene.example. Named in the ad")).toBeTruthy();
    fireEvent.change(screen.getByLabelText(/^What should they know/), { target: { value: " We met in Tampere. " } });
    press("Write it");
    expect(begun()).toEqual({ purpose: "note", to, said: "We met in Tampere.", agrees: true });
  });

  it("lets a model go on from the plain one, when there's more to say", () => {
    show();
    press("Write it: A note after applying");
    press("Write it");
    const done = (hooks.begin.mock.lastCall![1] as Options).onSuccess!;
    done(email({ own_words: "We met." }));
    expect(hooks.write).toHaveBeenCalledWith({ id: "e1", own_words: "We met." });
    cleanup();
    show();
    press("Write it: A note after applying");
    hooks.write.mockReset();
    press("Use the plain version");
    (hooks.begin.mock.lastCall![1] as Options).onSuccess!(email());
    expect(hooks.write).not.toHaveBeenCalled();
  });

  it("is the plain one in the demo, and when today's drafts are used up", () => {
    hooks.inDemo.mockReturnValue(true);
    show();
    press("Write it: A note after applying");
    expect(screen.queryByRole("button", { name: "Use the plain version" })).toBeNull();
    expect(screen.getByText(/^The demo asks no models/)).toBeTruthy();
    cleanup();
    hooks.inDemo.mockReturnValue(false);
    show([], {}, { emails_left: 0 });
    press("Write it: A note after applying");
    expect(screen.getByText(/^You've had today's 12 drafts/)).toBeTruthy();
    press("Write it");
    (hooks.begin.mock.lastCall![1] as Options).onSuccess!(email());
    expect(hooks.write).not.toHaveBeenCalled();
  });

  it("asks what the ad leaves open", () => {
    show();
    press("Write another email");
    pick("A question first");
    const button = screen.getByRole<HTMLButtonElement>("button", { name: "Write it" });
    expect(button.disabled).toBe(true);
    press(/^Add: ?What does the work pay/);
    expect(screen.queryByRole("button", { name: /^Add: / })).toBeNull();
    fireEvent.click(button);
    expect(begun()).toEqual({ purpose: "question", to, said: "What does the work pay?", agrees: true });
  });

  it("goes to someone else, or to somebody without an address", () => {
    show();
    press("Write it: A note after applying");
    pick("Petra Salo");
    fireEvent.change(screen.getByLabelText(/^Email address/), { target: { value: "petra@kaarnavene.example" } });
    expect(screen.getByRole<HTMLInputElement>("radio", { name: "Petra Salo" }).checked).toBe(true);
    press("Use the plain version");
    expect(begun()).toMatchObject({ to: { name: "Petra Salo", email: "petra@kaarnavene.example" } });
    pick("Someone else");
    fireEvent.change(screen.getByLabelText(/^Name/), { target: { value: "Aino Salmi" } });
    press("Use the plain version");
    expect(begun()).toMatchObject({ to: { name: "Aino Salmi", email: null } });
  });

  it("answers an invitation with a yes or with other times", () => {
    show([], { offers: [offer("invitation")] });
    press("Write an email");
    expect(screen.getByLabelText(/^Anything to add/)).toBeTruthy();
    pick("No, I need another one");
    fireEvent.change(screen.getByLabelText(/^When could you make it/), { target: { value: "on Friday" } });
    press("Write it");
    expect(begun()).toMatchObject({ purpose: "invitation", said: "on Friday", agrees: false });
  });

  it("opens from a link, unless it's written already", () => {
    const open = () => screen.queryByRole<HTMLInputElement>("radio", { name: "A question first" })?.checked;
    const { rerender } = show();
    const follow = (search: string) => {
      hooks.search.mockReturnValue(search);
      rerender(<EmailsCard application={{ ...application }} />);
    };
    expect(open()).toBeUndefined();
    // It can also be on the same page.
    window.history.replaceState(null, "", "/applications/a1?email=question#emails");
    follow("email=question");
    expect(open()).toBe(true);
    press("Cancel");
    expect(window.location.href).toMatch(/\/applications\/a1$/);
    follow("");
    expect(open()).toBeUndefined();
    cleanup();
    hooks.search.mockReturnValue("email=note");
    show([email()]);
    expect(screen.queryByRole("radio", { name: "A question first" })).toBeNull();
  });
});

describe("an email that's there", () => {
  it("opens in the person's own mail, and is noted down once it's sent", () => {
    show([email()]);
    const link = screen.getByRole("link", { name: "Open in Gmail" });
    const said = new URL(link.getAttribute("href")!).searchParams;
    expect([said.get("to"), said.get("su")]).toEqual(["neea@kaarnavene.example", "Backend Developer, Mira Lind"]);
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
    link.addEventListener("click", (event) => event.preventDefault());
    fireEvent.click(link);
    expect(screen.getByText(/^Once it's on its way/)).toBeTruthy();
    press("I've sent it");
    expect(hooks.sent).toHaveBeenCalledWith(true);
  });

  it("stays here while something in it is in doubt", () => {
    show([email({ in_doubt: 1 })]);
    expect(screen.queryByRole("link", { name: /^Open in/ })).toBeNull();
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "I've sent it" }).disabled).toBe(true);
    expect(screen.getByText("First settle what's underlined.")).toBeTruthy();
  });

  it("gets another subject and another person", () => {
    show([email()]);
    press("Change who it goes to and the subject");
    fireEvent.change(screen.getByLabelText("Subject"), { target: { value: "A question about the job" } });
    pick("Petra Salo");
    press("Save");
    expect(hooks.address.mock.lastCall![0]).toEqual({ to: { ...to, name: "Petra Salo", role: null, email: null }, subject: "A question about the job" });
  });

  it("brings the files that go with an application", () => {
    show([email({}, { purpose: "application" })]);
    press(/^Download ?Mira-Lind-CV\.pdf$/);
    expect(hooks.save).toHaveBeenCalledWith({ format: "pdf", only: "cv" });
    expect(screen.queryByText("Mira-Lind-Cover-Letter.pdf")).toBeNull();
  });

  it("stays the way it was sent, and can be taken back", () => {
    show([email({}, { sent_at: "2026-12-22T10:00:00Z" })]);
    const item = screen.getByRole("listitem", { name: "A note after applying" });
    expect(within(item).getByText(/^To Neea Turunen, /)).toBeTruthy();
    expect(screen.queryByRole("link", { name: /^Open in/ })).toBeNull();
    fireEvent.click(screen.getByText("What you wrote"));
    press("It wasn't sent");
    expect(hooks.sent).toHaveBeenCalledWith(false);
    press("Delete");
    expect(hooks.remove).toHaveBeenCalledOnce();
  });
});
