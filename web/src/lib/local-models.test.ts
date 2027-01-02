import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { carry, type Errand, findProgram, forgetHere, isHere, originsHere, rememberHere } from "./local-models";

const OLLAMA = "http://localhost:11434";
const ask = vi.fn<(url: string, how: RequestInit) => Promise<Response>>();
const errand = (more: Partial<Errand> = {}): Errand => ({
  id: "1",
  url: `${OLLAMA}/v1/chat/completions`,
  headers: { Authorization: "Bearer mine" },
  body: { model: "qwen3.8:14b" },
  seconds: 60,
  ...more,
});
/** A program that lets this page in for what `answers` has. Anything else fails like a closed door. */
function program(answers: Record<string, number>, running = true) {
  ask.mockImplementation((url, { mode }) => {
    if (mode === "no-cors")
      return running ? Promise.resolve(new Response()) : Promise.reject(new TypeError("Failed to fetch"));
    const status = answers[url.replace(OLLAMA, "")];
    return status ? Promise.resolve(new Response("{}", { status })) : Promise.reject(new TypeError("Failed to fetch"));
  });
}

beforeEach(() => vi.stubGlobal("fetch", ask));
afterEach(() => {
  ask.mockReset();
  vi.unstubAllGlobals();
  window.localStorage.clear();
});

describe("the programs that this browser knows", () => {
  it("keeps each once, and only those on this computer", () => {
    rememberHere(`${OLLAMA}/v1`);
    rememberHere(OLLAMA);
    rememberHere("http://127.0.0.1:1234/v1");
    expect(originsHere()).toEqual([OLLAMA, "http://127.0.0.1:1234"]);
    forgetHere(`${OLLAMA}/v1`);
    expect(originsHere()).toEqual(["http://127.0.0.1:1234"]);
    window.localStorage.setItem("landswell.local-models", "https://example.com http://localhost:1");
    expect(originsHere()).toEqual(["http://localhost:1"]);
  });

  it("knows what's here", () => {
    expect(["http://localhost:1/v1", "http://127.0.0.1"].every(isHere)).toBe(true);
    for (const other of ["https://localhost", "http://localhost.example.com", "http://192.168.1.2", "", "localhost"])
      expect(isHere(other), other).toBe(false);
  });
});

describe("carrying a question", () => {
  it("brings back what the program said", async () => {
    program({ "/v1/chat/completions": 404 });
    expect(await carry(errand(), [OLLAMA])).toEqual({
      status: 404,
      content: "{}",
    });
    const [, how] = ask.mock.calls[0]!;
    expect(how).toMatchObject({
      method: "POST",
      credentials: "omit",
      targetAddressSpace: "loopback",
    });
    expect(how.body).toBe('{"model":"qwen3.8:14b"}');
  });

  it("only looks when there's nothing to ask", async () => {
    program({ "/v1/models": 200 });
    await carry(errand({ url: `${OLLAMA}/v1/models`, body: null }), [OLLAMA]);
    expect(ask.mock.calls[0]![1]).toMatchObject({
      method: "GET",
      body: undefined,
    });
  });

  it("goes nowhere that nobody has connected in this browser", async () => {
    expect(await carry(errand(), ["http://localhost:1234"])).toEqual({
      hindered: "shut",
    });
    expect(await carry(errand({ url: "https://example.com/v1" }), [OLLAMA])).toEqual({ hindered: "shut" });
    expect(ask).not.toHaveBeenCalled();
  });

  it("says what was in the way", async () => {
    program({});
    expect(await carry(errand(), [OLLAMA])).toEqual({ hindered: "shut" });
    program({}, false);
    expect(await carry(errand(), [OLLAMA])).toEqual({
      hindered: "not_running",
    });
    ask.mockImplementation(
      (_, { signal }) =>
        new Promise((_resolve, reject) => signal?.addEventListener("abort", () => reject(new Error()))),
    );
    expect(await carry(errand({ seconds: 0.02 }), [OLLAMA])).toEqual({
      hindered: "slow",
    });
  });
});

describe("finding a program", () => {
  it("tries the usual folder first", async () => {
    program({ "/v1/models": 200 });
    expect(await findProgram("localhost:11434/", "")).toEqual({
      address: `${OLLAMA}/v1`,
    });
    program({ "/v1/models": 404, "/models": 200 });
    expect(await findProgram(OLLAMA, "")).toEqual({ address: OLLAMA });
    program({ "/v3/models": 401 });
    expect(await findProgram(`${OLLAMA}/v3/chat/completions`, " k ")).toEqual({
      address: `${OLLAMA}/v3`,
    });
    expect(ask.mock.lastCall![1].headers).toEqual({
      Authorization: "Bearer k",
    });
  });

  it("tells a closed door from an empty house", async () => {
    program({});
    expect(await findProgram(OLLAMA, "")).toEqual({ inTheWay: "shut" });
    program({}, false);
    expect(await findProgram(OLLAMA, "")).toEqual({ inTheWay: "not_running" });
    expect(await findProgram("https://example.com", "")).toEqual({
      inTheWay: "not_an_address",
    });
  });

  it("knows when the browser is what's in the way", async () => {
    program({}, false);
    vi.stubGlobal("navigator", {
      userAgent: "Chrome/150 Safari/537",
      permissions: { query: async () => ({ state: "denied" }) },
    });
    expect(await findProgram(OLLAMA, "")).toEqual({ inTheWay: "blocked" });
    vi.stubGlobal("navigator", {
      userAgent: "Mozilla/5.0 (Macintosh) Version/26.0 Safari/605.1.15",
    });
    expect(await findProgram(OLLAMA, "")).toEqual({ inTheWay: "unsupported" });
  });
});
