import type { QueryCache } from "@tanstack/react-query";

/**
 * Something changes here while the same thing is on its way from the API. What's on its way may be
 * from before the change, and it would take the change off the page again. So it's asked for anew.
 */
export function askAnewAfterChanges(cache: QueryCache): void {
  cache.subscribe((event) => {
    if (event.type !== "updated" || event.action.type !== "success" || !event.action.manual) return;
    const { query } = event;
    if (query.state.fetchStatus === "idle") return;
    // The same request as before, the next page of a list included. Whoever shows it sees its errors.
    query.fetch(undefined, { cancelRefetch: true, meta: query.state.fetchMeta ?? undefined }).catch(() => {});
  });
}
