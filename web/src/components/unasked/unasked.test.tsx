import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ApplicationDetail, JobSkill } from "@/lib/api/client";

import { BeginView } from "./begin-view";
import { ChangeWish } from "./change-wish";
import { WantedCard } from "./wanted-card";
import { OpenApplication, useWithoutAnAd } from "./without-an-ad";

type Options = { onSuccess?: (application: unknown) => void };
const { action, hooks, router, data } = vi.hoisted(() => {
  const action = () => ({
    mutate: vi.fn<(said?: unknown, options?: Options) => void>(), reset: vi.fn(),
    isPending: false, isSuccess: false, error: null as unknown,
  });
  return {
    action,
    hooks: { begin: action(), change: action() },
    router: { push: vi.fn() },
    data: { to: "", add: vi.fn(), application: undefined as unknown },
  };
});
vi.mock("next/navigation", () => ({
  useRouter: () => router,
  usePathname: () => "/applications/open",
  useSearchParams: () => new URLSearchParams(data.to && { to: data.to }),
}));
vi.mock("@/lib/api/companies", () => ({
  useCompanies: () => ({ data: [{ id: 1, slug: "kuura", name: "Kuura Data", open_jobs: 3 }, { id: 2, slug: "halla", name: "Halla", open_jobs: 0 }] }),
}));
vi.mock("@/lib/api/unasked", () => ({
  useKindsOfWork: () => ({
    data: {
      kinds: ["data_engineering", "analytics", "backend", "software", "frontend", "mobile", "ml", "cloud", "sales"].map(
        (value) => ({ value, label: `About ${value}` }),
      ),
    },
    error: null,
  }),
  useBeginOpenApplication: () => hooks.begin,
  useChangeOpenApplication: () => hooks.change,
}));
vi.mock("@/lib/api/applications", () => ({ useApplication: () => ({ data: data.application }) }));
vi.mock("@/components/profile/use-adding-skills", () => ({
  useAddingSkills: () => ({ add: data.add, busy: false, says: null }),
}));

const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));
const type = (name: string, value: string) =>
  fireEvent.change(screen.getByLabelText(new RegExp(`^${name}`)), { target: { value } });
const skill = (name: string, have: boolean): JobSkill => ({ slug: name.toLowerCase(), name, have, through: null });
const unasked = (more: Partial<NonNullable<ApplicationDetail["unasked"]>> = {}): NonNullable<ApplicationDetail["unasked"]> => ({
  role: "data_engineering", title: null, location: "Tampere", by: "others", ads: 12,
  must: [skill("SQL", true), skill("dbt", false)], nice: [], ...more,
});

beforeEach(() => {
  hooks.begin = action();
  hooks.change = action();
  router.push.mockReset();
  Object.assign(data, { to: "", add: vi.fn(), application: undefined });
});
afterEach(cleanup);

describe("a new open application", () => {
  it("needs an employer and a kind of work", () => {
    render(<BeginView />);
    press("Put it on your board");
    expect(screen.getByText("Say which employer")).toBeTruthy();
    expect(screen.getByText("Pick one kind of work.")).toBeTruthy();
    expect(hooks.begin.mutate).not.toHaveBeenCalled();
  });

  it("goes on the board, and on to its page", () => {
    data.to = "Halla";
    render(<BeginView />);
    // They have nothing open, so there's nothing to look at first.
    expect(screen.queryByRole("status")).toBeNull();
    fireEvent.click(screen.getByLabelText("About analytics"));
    type("Title", "Analyst of winter roads");
    press("Put it on your board");
    const [body, options] = hooks.begin.mutate.mock.lastCall!;
    expect(body).toEqual({ company: "Halla", role: "analytics", title: "Analyst of winter roads", location: null });
    act(() => options!.onSuccess!({ id: "a1" }));
    expect(router.push).toHaveBeenCalledWith("/applications/a1");
  });

  it("points to their open jobs", () => {
    render(<BeginView />);
    type("Employer", "kuura data");
    expect(screen.getByRole("link", { name: "3 open jobs" }).getAttribute("href")).toBe("/jobs?company=kuura");
  });

  it("has the rare kinds of work behind a button", () => {
    render(<BeginView />);
    expect(screen.queryByLabelText("About sales")).toBeNull();
    press("More kinds of work");
    expect(screen.getByLabelText("About sales")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "More kinds of work" })).toBeNull();
  });
});

describe("one that's there", () => {
  it("can be about something else", () => {
    render(<ChangeWish applicationId="a1" unasked={unasked()} />);
    press("Change");
    expect((screen.getByLabelText("About data_engineering") as HTMLInputElement).checked).toBe(true);
    fireEvent.click(screen.getByLabelText("About backend"));
    type("Place", "");
    press("Save");
    const [body, options] = hooks.change.mutate.mock.lastCall!;
    expect(body).toEqual({ role: "backend", title: null, location: null });
    act(() => options!.onSuccess!({}));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("shows what such jobs ask for, and adds what someone knows", () => {
    render(<WantedCard unasked={unasked()} />);
    expect(screen.getByText(/^From 12 open jobs of this kind/)).toBeTruthy();
    press("Add dbt to your profile");
    expect(data.add).toHaveBeenCalledWith(["dbt"]);
  });

  it("says so when there are too few of them", () => {
    render(<WantedCard unasked={unasked({ by: null, ads: 2, must: [] })} />);
    expect(screen.getByText(/^Too few jobs of this kind/)).toBeTruthy();
    expect(screen.queryByText(/isn't on your profile/)).toBeNull();
  });

  it("tells everything on its page that there's no ad", () => {
    const Word = () => <p>{useWithoutAnAd() ? "no ad" : "an ad"}</p>;
    data.application = { unasked: null };
    const { rerender } = render(<OpenApplication id="a1"><Word /></OpenApplication>);
    expect(screen.getByText("an ad")).toBeTruthy();
    data.application = { unasked: unasked() };
    rerender(<OpenApplication id="a1"><Word /></OpenApplication>);
    expect(screen.getByText("no ad")).toBeTruthy();
  });
});
