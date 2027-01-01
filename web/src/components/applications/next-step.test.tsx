import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Application } from "@/lib/api/client";

import { NextStepCard } from "./next-step";

const mutate = vi.fn();
vi.mock("@/lib/api/applications", () => ({
  useChangeApplication: () => ({ mutate, isPending: false, error: null }),
}));

beforeEach(() => {
  mutate.mockReset();
  vi.useFakeTimers({ now: new Date(2026, 11, 22, 10, 0), toFake: ["Date"] });
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const job = { title: "Data Engineer", company: { name: "Example Oy" } };
const show = (stage: Application["stage"], next: Application["next"] = null, applied_on: string | null = null) =>
  render(<NextStepCard application={{ id: "a", stage, next, applied_on, job } as unknown as Application} />);
const followUp = () => screen.queryByRole("link", { name: "Write a follow-up" });
const said = () => mutate.mock.calls.map(([change]) => change);

describe("NextStepCard", () => {
  it("saves what to do, with or without a day", () => {
    show("interview");
    const save = screen.getByRole<HTMLButtonElement>("button", { name: "Save" });
    expect(save.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("What"), { target: { value: "  Call Laura " } });
    fireEvent.click(save);
    fireEvent.change(screen.getByLabelText(/^When/), { target: { value: "2026-12-28" } });
    fireEvent.click(save);
    expect(said()).toEqual([
      { id: "a", next: { text: "Call Laura", on: null } },
      { id: "a", next: { text: "Call Laura", on: "2026-12-28" } },
    ]);
  });

  it("says when it's due, and when it's late", () => {
    show("interview", { text: "Interview", on: "2026-12-28" });
    expect(screen.getByText("Mon 28 Dec, in 6 days")).toBeTruthy();
    cleanup();
    show("interview", { text: "Interview", on: "2026-12-19" });
    expect(screen.getByText("Sat 19 Dec, 3 days ago")).toBeTruthy();
  });

  it("clears a step that's done", () => {
    show("offer", { text: "Answer the offer", on: null });
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(said()).toEqual([{ id: "a", next: null }]);
  });

  it("changes a step without losing what it said", () => {
    show("offer", { text: "Answer the offer", on: "2026-12-23" });
    fireEvent.click(screen.getByRole("button", { name: "Change" }));
    expect(screen.getByLabelText<HTMLInputElement>("What").value).toBe("Answer the offer");
    fireEvent.change(screen.getByLabelText(/^When/), { target: { value: "2026-12-24" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(said()).toEqual([{ id: "a", next: { text: "Answer the offer", on: "2026-12-24" } }]);
  });

  it("offers to ask how it's going after ten days", () => {
    show("applied");
    fireEvent.click(screen.getByRole("button", { name: "Plan to ask how it's going on Mon 4 Jan 2027" }));
    expect(said()).toEqual([{ id: "a", next: { text: "Ask how it's going", on: "2027-01-04" } }]);
  });

  it("leads to a follow-up once an employer has been silent for ten days", () => {
    show("applied", null, "2026-12-13");
    expect(followUp()).toBeNull();
    cleanup();
    show("applied", null, "2026-12-10");
    expect(screen.getByText("You applied 12 days ago. No answer yet?")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^Plan to ask/ })).toBeNull();
    expect(followUp()?.getAttribute("href")).toBe("/applications/a?email=follow_up#emails");
    fireEvent.click(screen.getByRole("button", { name: "Close it as unanswered" }));
    expect(said()).toEqual([{ id: "a", stage: "closed", outcome: "no_answer" }]);
  });

  it("does so on the day someone planned to ask, not before", () => {
    const planned = (on: string) => show("applied", { text: "Ask how it's going", on }, "2026-12-15");
    planned("2026-12-23");
    expect(followUp()).toBeNull();
    cleanup();
    planned("2026-12-22");
    expect(followUp()).toBeTruthy();
  });

  it("has nothing to say about a closed application", () => {
    const { container } = show("closed");
    expect(container.innerHTML).toBe("");
  });
});
