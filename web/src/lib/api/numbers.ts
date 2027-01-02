import { cacheLife } from "next/cache";

import { publicEnv } from "@/lib/env";

import type { Schemas } from "./client";

export type Numbers = Schemas["NumbersOut"];
export type AskedFor = Schemas["AskedForOut"];
export type AskedForInFinland = Schemas["AskedForInFinlandOut"];

/** What anyone may ask the API, or null when it doesn't answer: it has just been deployed, or
 * it's down. */
async function ask<Answer>(path: string): Promise<Answer | null> {
  try {
    const response = await fetch(`${publicEnv().apiUrl}${path}`, { signal: AbortSignal.timeout(10_000) });
    return response.ok ? ((await response.json()) as Answer) : null;
  } catch {
    return null;
  }
}

/** Read again every hour, and sooner without an answer. */
const anHour = (answered: boolean) => ({ stale: 300, revalidate: answered ? 3600 : 300, expire: 30 * 86_400 });

/** How many jobs are open and how many employers they come from. The first page does without
 * them when there's no answer. */
export async function readNumbers(): Promise<Numbers | null> {
  "use cache";
  const numbers = await ask<Numbers>("/numbers");
  cacheLife(anHour(numbers !== null));
  return numbers?.open_jobs ? numbers : null;
}

/** What the open tech jobs in Finland ask for. */
export async function readAskedFor(): Promise<AskedForInFinland | null> {
  "use cache";
  const asked = await ask<AskedForInFinland>("/numbers/skills");
  cacheLife(anHour(asked !== null));
  return asked?.all.jobs ? asked : null;
}
