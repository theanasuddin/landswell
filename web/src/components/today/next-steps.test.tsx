import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Application, Nudge } from "@/lib/api/client";
import { applicationsKey, meKey, nudgesKey } from "@/lib/api/keys";

import { NextSteps } from "./next-steps";

const api = vi.hoisted(() => ({ GET: vi.fn(), PUT: vi.fn(), POST: vi.fn(), PATCH: vi.fn() }));
vi.mock("@/lib/api/client", () => ({ getApi: () => api }));

const nudge = (kind: Nudge["kind"], title: string, id: string | null = "a"): Nudge => ({
  kind,
  key: `${kind}:${id ?? "example oy"}`,
  title,
  text: "",
  application_id: id,
  employer: "Example Oy",
});
const PLAN = nudge("plan", "What's next with Example Oy?", "b");
const SEND = nudge("send_it", "Your letter for Example Oy is ready to go");
const ASK = nudge("follow_up", "No answer yet from Example Oy");
const NOTE = nudge("note", "Write Neea Turunen a few lines", "c");
const SKIP = nudge("skip_employer", "You've turned down 3 jobs at Example Oy", null);

const application = {
  id: "a",
  stage: "applied",
  applied_on: "2026-12-01",
  next: null,
  job: { id: 1, title: "Data Engineer", company: { name: "Example Oy" }, application: null },
} as unknown as Application;
const answer = (data: unknown) => Promise.resolve({ data, response: { ok: true, status: 200 } });

function show(...given: (Nudge | Application)[]) {
  const nudges = given.filter((each) => "kind" in each);
  const planned = given.find((each) => "stage" in each) ?? application;
  const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } });
  queryClient.setQueryData(applicationsKey, { items: [planned] });
  queryClient.setQueryData(nudgesKey, nudges);
  queryClient.setQueryData(meKey, { preferences: { excluded_companies: ["Other Oy"], keywords: [] } });
  // What's left, once something is done about one of them.
  const later = (...left: Nudge[]) => api.GET.mockImplementation(() => answer(left));
  const { container } = render(
    <QueryClientProvider client={queryClient}>
      <NextSteps />
    </QueryClientProvider>,
  );
  return { container, later };
}

const titles = () => screen.queryAllByRole("heading", { level: 3 }).map((title) => title.textContent);
const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

beforeEach(() => vi.clearAllMocks());
afterEach(cleanup);

describe("NextSteps", () => {
  it("leads to where each can be done", () => {
    show(PLAN, SEND);
    expect(titles()).toEqual([PLAN.title, SEND.title]);
    expect(screen.getByRole("link", { name: "Plan it" }).getAttribute("href")).toBe("/applications/b#next-step");
    expect(screen.getByRole("link", { name: "Send it" }).getAttribute("href")).toBe("/applications/a");
  });

  it("shows the way to the board, unless the list above it does", () => {
    const board = () => screen.queryByRole("link", { name: "Go to your board" });
    show(PLAN);
    expect(board()).toBeTruthy();
    cleanup();
    const day = new Date().toISOString().slice(0, 10);
    show(PLAN, { ...application, next: { text: "Call Laura", on: day } } as Application);
    expect(board()).toBeNull();
  });

  it("puts one off, and makes room for another", async () => {
    const { later } = show(PLAN, SEND);
    api.PUT.mockReturnValue(answer(undefined));
    later(SEND, SKIP);
    click(`Not now: ${PLAN.title}`);
    await waitFor(() => expect(titles()).toEqual([SEND.title, SKIP.title]));
    expect(api.PUT).toHaveBeenCalledWith("/applications/nudges/not-now", { body: { key: PLAN.key } });
  });

  it("keeps an employer's jobs out from now on", async () => {
    const { later } = show(SKIP);
    api.PUT.mockImplementation((_: string, { body }: { body: object }) => answer(body));
    later();
    click("Skip its jobs");
    await waitFor(() => expect(titles()).toEqual([]));
    expect(api.PUT).toHaveBeenCalledWith("/me/preferences", {
      body: { excluded_companies: ["Other Oy", "Example Oy"], keywords: [] },
    });
  });

  it("leads to the email that helps", () => {
    show(ASK, NOTE);
    const at = (name: string) => screen.getByRole("link", { name }).getAttribute("href");
    expect(at("Write a follow-up")).toBe("/applications/a?email=follow_up#emails");
    expect(at("Write it")).toBe("/applications/c?email=note#emails");
  });

  it("isn't there when nothing slips", () => {
    expect(show().container.innerHTML).toBe("");
  });
});
