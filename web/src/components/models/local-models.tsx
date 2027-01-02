"use client";

import { useEffect } from "react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { isBusy, onBusy } from "@/lib/api/busy";
import { getApi } from "@/lib/api/client";
import { call } from "@/lib/api/errors";
import { type Brought, carry, type Errand, originsHere } from "@/lib/local-models";

import { useOriginsHere } from "./use-origins-here";

/** Most requests are over before this, and none of those asks a model. */
const A_MOMENT = 700;
/** How much longer we listen when everything seems to be done, and after a page has loaded: something may
 * have been under way when it was closed. */
const A_WHILE = 8_000;
const AT_FIRST = 25_000;
const AFTER_TROUBLE = 3_000;

export type Post = {
  look: (origins: string[], working: string[]) => Promise<Errand[]>;
  bring: (id: string, answer: Brought) => Promise<unknown>;
};

const api: Post = {
  look: async (at, working) =>
    (await call(getApi().GET("/models/errands", { params: { query: { at, working } } }))).errands,
  bring: (errand_id, answer) =>
    call(
      getApi().PUT("/models/errands/{errand_id}", {
        params: { path: { errand_id } },
        body: { content: "", ...answer },
      }),
    ),
};

/** Takes questions to the programs on this computer as long as this page is open and something's being
 * written. Returns a function that ends it. */
export function keepCarrying(post: Post = api): () => void {
  const working = new Set<string>();
  let stopped = false;
  let listening = false;
  let until = Date.now() + AT_FIRST;

  async function takeThere(errand: Errand) {
    working.add(errand.id);
    try {
      const answer = await carry(errand);
      await post.bring(errand.id, answer).catch(() => post.bring(errand.id, answer));
    } catch {
      // We're offline, or nobody waits any more.
    }
    working.delete(errand.id);
    until = Date.now() + A_WHILE;
  }

  async function listen() {
    if (listening) return;
    listening = true;
    while (!stopped && originsHere().length && (isBusy() || working.size || Date.now() < until)) {
      try {
        const errands = await post.look(originsHere(), [...working]);
        errands.forEach((errand) => void takeThere(errand));
      } catch {
        await new Promise((resolve) => setTimeout(resolve, AFTER_TROUBLE));
      }
    }
    listening = false;
  }

  void listen();
  const stop = onBusy(() => {
    setTimeout(() => {
      if (isBusy()) void listen();
    }, A_MOMENT);
  });
  return () => {
    stopped = true;
    stop();
  };
}

/** Nothing to see. Only for browsers in which someone has connected a program on their computer. */
export function LocalModels() {
  const inDemo = useInDemo();
  const origins = useOriginsHere();
  const any = !inDemo && origins.length > 0;
  useEffect(() => (any ? keepCarrying() : undefined), [any]);
  return null;
}
