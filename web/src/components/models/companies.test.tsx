import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ModelChoices } from "@/lib/api/client";
import { choicesWith, SONNET } from "@/lib/models.fixture";

import { Companies } from "./companies";

const { change } = vi.hoisted(() => ({
  change: { mutate: vi.fn(), isPending: false, variables: undefined as object | undefined, error: null },
}));
vi.mock("@/lib/api/models", () => ({ useLetCompanyRead: () => change }));

beforeEach(() => {
  vi.clearAllMocks();
  Object.assign(change, { isPending: false, variables: undefined });
});
afterEach(cleanup);

const withNobody = (choices: ModelChoices): ModelChoices => ({
  ...choices,
  companies: choices.companies.map((each) => ({ ...each, allowed: false })),
});
const isOn = (name: string) => screen.getByRole<HTMLInputElement>("switch", { name }).checked;

describe("Who may read someone's texts", () => {
  it("names the companies with what they run", () => {
    render(<Companies choices={choicesWith()} />);
    expect(screen.getByText(/^Asked first, and keeps nothing\. .* Runs gpt-oss-120b and Qwen 3\.8 27B\.$/)).toBeTruthy();
    expect(screen.getByText(/may be read by Microsoft's staff\. Runs gpt-oss-120b and GPT-4\.1 mini\.$/)).toBeTruthy();
    expect(screen.queryByRole("switch", { name: "Cloudflare" })).toBeNull();
  });

  it("rules one out", () => {
    render(<Companies choices={choicesWith()} />);
    fireEvent.click(screen.getByRole("switch", { name: "Microsoft" }));
    expect(change.mutate).toHaveBeenCalledExactlyOnceWith({ company: "azure", allowed: false });
  });

  it("shows the change while it's being saved", () => {
    Object.assign(change, { isPending: true, variables: { company: "azure", allowed: false } });
    render(<Companies choices={choicesWith()} />);
    expect([isOn("Groq"), isOn("Microsoft")]).toEqual([true, false]);
  });

  it("says so when nobody is left", () => {
    render(<Companies choices={withNobody(choicesWith())} />);
    expect(screen.getByRole("status").textContent).toMatch(/^Nobody is left to write for you\./);
  });

  it("is fine with that when their own model does everything", () => {
    const all = { writing: SONNET, cv: SONNET, interview: SONNET, agent: SONNET };
    render(<Companies choices={withNobody(choicesWith(all, {}))} />);
    expect(screen.queryByRole("status")).toBeNull();
  });
});
