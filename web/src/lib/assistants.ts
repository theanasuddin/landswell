import type { Assistant, AssistantWish } from "./api/client";

/** What an app puts into the address of our page, by the names that OAuth has for it. */
const NEEDED = ["client_id", "redirect_uri"] as const;
const OTHERS = ["response_type", "code_challenge", "code_challenge_method", "scope", "state", "resource"] as const;

/** What an app asks for. Null when someone came by themselves. */
export function wishIn(params: URLSearchParams): AssistantWish | null {
  const [client_id, redirect_uri] = NEEDED.map((name) => params.get(name));
  if (!client_id || !redirect_uri) return null;
  const others = OTHERS.flatMap((name) => {
    const value = params.get(name);
    return value === null ? [] : [[name, value]];
  });
  return { response_type: "", code_challenge: "", code_challenge_method: "", ...Object.fromEntries(others), client_id, redirect_uri };
}

/** What one that's connected may do. */
export const mayDo = ({ may_change }: Pick<Assistant, "may_change">) =>
  may_change ? "Can look, and put things on your board" : "Can only look";
