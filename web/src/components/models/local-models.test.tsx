import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { getBusy } from "@/lib/api/busy";
import { type Errand, rememberHere } from "@/lib/local-models";

import { keepCarrying, type Post } from "./local-models";

const ORIGIN = "http://localhost:11434";
const question: Errand = {
  id: "q1",
  url: `${ORIGIN}/v1/chat/completions`,
  headers: {},
  body: { model: "m" },
  seconds: 60,
};

/** Our server: it has these questions, and holds each look for a second when there's none. */
function server(...waiting: Errand[][]) {
  const look = vi.fn<Post["look"]>(async () => {
    const next = waiting.shift();
    if (!next?.length) await new Promise((resolve) => setTimeout(resolve, 1_000));
    return next ?? [];
  });
  return { look, bring: vi.fn<Post["bring"]>(async () => undefined) };
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response("an answer")),
  );
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  window.localStorage.clear();
});

it("leaves our server alone when there's no program on this computer", async () => {
  const post = server();
  const stop = keepCarrying(post);
  const done = getBusy();
  await vi.advanceTimersByTimeAsync(5_000);
  expect(post.look).not.toHaveBeenCalled();
  done();
  stop();
});

it("listens for a while after a page has loaded, and then only while something's under way", async () => {
  rememberHere(ORIGIN);
  const post = server();
  const stop = keepCarrying(post);
  await vi.advanceTimersByTimeAsync(40_000);
  const looks = post.look.mock.calls.length;
  expect(looks).toBeGreaterThan(20);
  await vi.advanceTimersByTimeAsync(60_000);
  expect(post.look).toHaveBeenCalledTimes(looks);

  // Saving something takes no time and asks no model.
  getBusy()();
  await vi.advanceTimersByTimeAsync(5_000);
  expect(post.look).toHaveBeenCalledTimes(looks);
  const done = getBusy();
  await vi.advanceTimersByTimeAsync(20_000);
  expect(post.look.mock.calls.length).toBeGreaterThan(looks + 10);
  done();
  stop();
});

it("takes a question there, says that it's at it, and brings back the answer", async () => {
  rememberHere(ORIGIN);
  let answer: (response: Response) => void = () => {};
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise<Response>((resolve) => (answer = resolve))),
  );
  const post = server([question]);
  const stop = keepCarrying(post);
  await vi.advanceTimersByTimeAsync(3_000);
  expect(post.look).toHaveBeenLastCalledWith([ORIGIN], ["q1"]);
  expect(post.bring).not.toHaveBeenCalled();
  answer(new Response("My answer"));
  await vi.advanceTimersByTimeAsync(2_000);
  expect(post.bring).toHaveBeenCalledExactlyOnceWith("q1", {
    status: 200,
    content: "My answer",
  });
  expect(post.look).toHaveBeenLastCalledWith([ORIGIN], []);
  stop();
});

it("tries again when our server doesn't answer", async () => {
  rememberHere(ORIGIN);
  const post = server();
  post.look.mockRejectedValueOnce(new Error("offline"));
  post.look.mockResolvedValueOnce([question]);
  post.bring.mockRejectedValueOnce(new Error("offline"));
  const stop = keepCarrying(post);
  await vi.advanceTimersByTimeAsync(6_000);
  expect(post.bring).toHaveBeenCalledTimes(2);
  stop();
});
