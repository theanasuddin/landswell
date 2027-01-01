import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import type { WrittenText, WrittenTexts } from "./client";
import { stopAnswering, useAnswerAll, useAnswering } from "./forms";
import { textsKey } from "./keys";

interface Sent {
  params: { path: { text_id: string } };
}
const api = vi.hoisted(() => ({ GET: vi.fn(), POST: vi.fn<(path: string, sent: Sent) => Promise<unknown>>() }));
vi.mock("./client", () => ({ getApi: () => api }));

const text = (id: string, changes: Partial<WrittenText> = {}) =>
  ({ id, kind: "answer", question: id, body: "", only_you: null, asks: null, earlier: null, status: "draft", problem: null, ...changes }) as WrittenText;

/** The server's answer for one question: the states of its text, one after the other. */
const stream = (...states: WrittenText[]) =>
  new Response(states.map((state) => `data: ${JSON.stringify(state)}\n\n`).join("")).body;

let client: QueryClient;
const known = () => client.getQueryData<WrittenTexts>(textsKey("app"))!.answers;
const asked = () => api.POST.mock.calls.map(([, { params }]) => params.path.text_id);

function start() {
  const wrapper = ({ children }: { children: ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  return renderHook(() => ({ all: useAnswerAll("app"), now: useAnswering("app") }), { wrapper }).result;
}

beforeEach(() => {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  client.setQueryData(textsKey("app"), { letter: null, emails: [], answers: [text("one"), text("two"), text("three")] });
  api.POST.mockReset();
  api.GET.mockReset();
});
afterEach(cleanup);

it("answers one question after the other", async () => {
  api.POST.mockImplementation(async (_path, { params }) => {
    const id = params.path.text_id;
    // Nobody else is being written meanwhile.
    expect(known().filter(({ status }) => status === "writing")).toEqual([]);
    await waitFor(() => expect(result.current.now.ids).toEqual(["one", "two", "three"]));
    return { data: stream(text(id, { status: "writing" }), text(id, { body: "Yes." })), response: new Response() };
  });
  const result = start();
  act(() => result.current.all.mutate(["one", "two", "three"]));
  await waitFor(() => expect(result.current.all.isSuccess).toBe(true));
  expect(result.current.now.ids).toEqual([]);
  expect(asked()).toEqual(["one", "two", "three"]);
  expect(known().map(({ body }) => body)).toEqual(["Yes.", "Yes.", "Yes."]);
});

it("leaves out what they've answered themselves meanwhile, and stops when they ask for that", async () => {
  client.setQueryData(textsKey("app"), { letter: null, emails: [], answers: [text("one", { body: "Mine." }), text("two"), text("three")] });
  api.POST.mockImplementation(() => {
    stopAnswering("app");
    return Promise.resolve({ data: stream(text("two", { body: "Yes." })), response: new Response() });
  });
  const result = start();
  act(() => result.current.all.mutate(["one", "two", "three"]));
  await waitFor(() => expect(result.current.all.isSuccess).toBe(true));
  expect(asked()).toEqual(["two"]);
});

it("doesn't go on when no model has time, or the connection is gone", async () => {
  api.POST.mockResolvedValueOnce({ data: stream(text("one", { problem: "models_busy" })), response: new Response() });
  const result = start();
  act(() => result.current.all.mutate(["one", "two"]));
  await waitFor(() => expect(result.current.all.isSuccess).toBe(true));
  expect(asked()).toEqual(["one"]);

  api.POST.mockRejectedValueOnce(new TypeError("Failed to fetch"));
  act(() => result.current.all.mutate(["two", "three"]));
  await waitFor(() => expect(result.current.now.error).toBeTruthy());
  expect(asked()).toEqual(["one", "two"]);
});
