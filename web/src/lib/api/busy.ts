/** Requests that may ask a language model, as long as they're under way. A model on someone's own
 * computer is asked by the page that's open there, and this says when that page has to listen. */

let underWay = 0;
const listeners = new Set<() => void>();

export function isBusy(): boolean {
  return underWay > 0;
}

/** Returns a function that says it's over. */
export function getBusy(): () => void {
  underWay += 1;
  listeners.forEach((tell) => tell());
  let over = false;
  return () => {
    if (!over) underWay -= 1;
    over = true;
  };
}

/** `tell` is called whenever something begins. */
export function onBusy(tell: () => void): () => void {
  listeners.add(tell);
  return () => void listeners.delete(tell);
}

/** Looking at things asks nobody, unless it's a look at which models there are. And carrying the
 * questions doesn't count, or it would never end. */
function mayAskAModel({ method, url }: Request): boolean {
  const { pathname } = new URL(url);
  if (pathname.startsWith("/models/errands")) return false;
  return method !== "GET" || pathname.startsWith("/models/connections/");
}

export async function fetchAndSay(request: Request): Promise<Response> {
  if (!mayAskAModel(request)) return fetch(request);
  const done = getBusy();
  try {
    return await fetch(request);
  } finally {
    done();
  }
}
