/**
 * Models on the computer that someone sits at, in programs such as Ollama and LM Studio. Our server can't
 * reach them, and this page can, if the browser and the program let it. So the page finds the
 * program, and while something's being written it takes the questions there and brings back what the
 * model said.
 *
 * It only ever asks the programs that the person has connected in this browser.
 */

/** As in `landswell.llm.errands`. */
export type Hindrance = "not_running" | "shut" | "slow" | "too_long";
/** What the page finds out by itself besides. */
export type InTheWay = "not_running" | "shut" | "blocked" | "unsupported" | "not_an_address";

export type Errand = {
  id: string;
  url: string;
  headers: Record<string, string>;
  body: Record<string, unknown> | null;
  seconds: number;
};
export type Brought = { status: number; content: string } | { hindered: Hindrance };

const KEPT = "landswell.local-models";
/** What our server takes, in characters. */
const MOST = 4_000_000;
const HERE = ["localhost", "127.0.0.1"];

// Which programs this browser knows

const listeners = new Set<() => void>();

/** A string, so that it's the same as long as nothing changes. */
export function readKept(): string {
  try {
    return window.localStorage.getItem(KEPT) ?? "";
  } catch {
    return "";
  }
}

/** "http://localhost:11434" and the like. */
export function originsHere(kept = readKept()): string[] {
  return kept.split(" ").filter((origin) => origin && isHere(origin));
}

function keep(origins: string[]): void {
  try {
    window.localStorage.setItem(KEPT, origins.join(" "));
  } catch {
    // Without it, this works until the next page load at best.
  }
  listeners.forEach((tell) => tell());
}

export function onKept(tell: () => void): () => void {
  listeners.add(tell);
  window.addEventListener("storage", tell);
  return () => {
    listeners.delete(tell);
    window.removeEventListener("storage", tell);
  };
}

export function rememberHere(address: string): void {
  keep([...new Set([...originsHere(), new URL(address).origin])]);
}

export function forgetHere(address: string): void {
  keep(originsHere().filter((origin) => origin !== new URL(address).origin));
}

/** Whether an address is on the computer of whoever looks at it. */
export function isHere(address: string): boolean {
  try {
    const { protocol, hostname } = new URL(address);
    return protocol === "http:" && HERE.includes(hostname);
  } catch {
    return false;
  }
}

// Asking them

/** Chrome wants to hear that we know where this goes. The others don't mind. */
function toHere(more: RequestInit): RequestInit {
  return {
    credentials: "omit",
    cache: "no-store",
    ...more,
    targetAddressSpace: "loopback",
  } as RequestInit;
}

/** What a question brought, or why it got nowhere. */
export async function carry(errand: Errand, origins = originsHere()): Promise<Brought> {
  const { origin } = new URL(errand.url);
  if (!origins.includes(origin)) return { hindered: "shut" };
  const late = AbortSignal.timeout(errand.seconds * 1000);
  try {
    const response = await fetch(
      errand.url,
      toHere({
        method: errand.body ? "POST" : "GET",
        headers: {
          ...(errand.body ? { "Content-Type": "application/json" } : {}),
          ...errand.headers,
        },
        body: errand.body ? JSON.stringify(errand.body) : undefined,
        signal: late,
      }),
    );
    const content = await response.text();
    return content.length > MOST ? { hindered: "too_long" } : { status: response.status, content };
  } catch {
    if (late.aborted) return { hindered: "slow" };
    return { hindered: (await isThere(origin)) ? "shut" : "not_running" };
  }
}

/** Whether anything answers. What it says stays hidden from us, so it needn't let us in for this. */
async function isThere(origin: string): Promise<boolean> {
  try {
    await fetch(origin, toHere({ mode: "no-cors", signal: AbortSignal.timeout(5_000) }));
    return true;
  } catch {
    return false;
  }
}

async function mayReachHere(): Promise<boolean> {
  try {
    const { state } = await navigator.permissions.query({
      name: "loopback-network" as PermissionName,
    });
    return state !== "denied";
  } catch {
    // The browser doesn't know this permission, so it doesn't ask for it either.
    return true;
  }
}

/** Safari blocks the computer it runs on like any other address without https. */
function isSafari(): boolean {
  const { userAgent } = navigator;
  return /Safari\//.test(userAgent) && !/Chrom|Edg|Android/.test(userAgent);
}

/**
 * Where a program takes questions. People give its address, and the questions go to a folder there
 * that's nearly always called "v1". The first look makes Chrome ask whether this page may.
 */
export async function findProgram(said: string, key: string): Promise<{ address: string } | { inTheWay: InTheWay }> {
  const typed = said.trim().replace(/\/+$/, "");
  const whole = /^[a-z]+:\/\//i.test(typed) ? typed : `http://${typed}`;
  if (!isHere(whole)) return { inTheWay: "not_an_address" };
  const { origin, pathname } = new URL(whole);
  const there = `${origin}${pathname.replace(/\/+$/, "").replace(/\/(models|chat\/completions)$/, "")}`;
  const headers: Record<string, string> = key.trim() ? { Authorization: `Bearer ${key.trim()}` } : {};
  const places = /\/v\d+\w*$/.test(there) ? [there] : [`${there}/v1`, there];
  for (const address of places) {
    try {
      const response = await fetch(`${address}/models`, toHere({ headers }));
      if (response.status !== 404) return { address };
    } catch {
      if (isSafari()) return { inTheWay: "unsupported" };
      if (!(await mayReachHere())) return { inTheWay: "blocked" };
      return { inTheWay: (await isThere(origin)) ? "shut" : "not_running" };
    }
  }
  return { address: places[0]! };
}
