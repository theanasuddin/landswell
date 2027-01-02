import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CvForJob } from "@/lib/api/client";

import { SuggestionsCard } from "./suggestions-card";

const { inDemo, suggest } = vi.hoisted(() => ({
  inDemo: vi.fn(() => false),
  suggest: { mutate: vi.fn(), isPending: false, error: null },
}));
vi.mock("@/components/demo/use-in-demo", () => ({ useInDemo: () => inDemo() }));
vi.mock("@/components/models/model-button", () => ({ ModelButton: () => null }));
vi.mock("@/lib/api/cvs", () => ({
  useSuggestCv: () => suggest,
  useAcceptAllChanges: () => ({ mutate: vi.fn(), isPending: false, error: null }),
  useStartCvOver: () => ({ mutate: vi.fn(), reset: vi.fn(), isPending: false, error: null }),
}));

const show = (changes: Partial<CvForJob> = {}) =>
  render(
    <SuggestionsCard
      applicationId="a"
      cv={{
        status: "none", changes: [], open: 0, accepted: 0, steps: [], left: 8, a_day: 8, can_write: true, new_wordings: true,
        made_by: null, problem: null, retry_at: null, recorded: null, ...changes,
      } as unknown as CvForJob}
      onShowFirst={vi.fn()}
    />,
  );
const recorded = { application_id: "a", company: "Kaarnavene Labs" };

beforeEach(() => suggest.mutate.mockReset());
afterEach(() => {
  inDemo.mockReturnValue(false);
  cleanup();
});

describe("SuggestionsCard", () => {
  it("asks a model, and says how often that goes today", () => {
    show();
    expect(screen.getByText(/8 of 8 left today/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Suggest changes" }));
    expect(suggest.mutate).toHaveBeenCalledOnce();
  });

  it("plays a recording in the demo", () => {
    inDemo.mockReturnValue(true);
    const step = { kind: "read", title: "Read the ad and your CV", status: "done", found: null, made_by: null, milliseconds: 0, changes: [] };
    show({ recorded, status: "ready", steps: [step] as unknown as CvForJob["steps"] });
    expect(screen.getByText(/so this is a recording/)).toBeTruthy();
    expect(screen.queryByText(/left today/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Watch a model look at it" }));
    expect(suggest.mutate).toHaveBeenCalledOnce();
  });

  it("leads to that one from the CV for another job", () => {
    inDemo.mockReturnValue(true);
    show({ recorded: { ...recorded, application_id: "b" } });
    expect(screen.getByRole("link", { name: "watch how one went through the CV for Kaarnavene Labs" }).getAttribute("href")).toBe(
      "/applications/b/cv",
    );
    expect(screen.queryByRole("button", { name: /Suggest|Watch/ })).toBeNull();
  });

  it("offers what works when there's no recording", () => {
    inDemo.mockReturnValue(true);
    show();
    expect(screen.getByText("The demo asks no models, but you can change any line of this CV yourself.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Suggest|Watch/ })).toBeNull();
  });
});
