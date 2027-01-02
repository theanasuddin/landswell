export const HOME_PATH = "/today";

/** Whether someone who came in with their email has yet to type a code from their phone. */
export const wantsACode = (factors: { factor_type: string; status: string }[] | undefined) =>
  Boolean(factors?.some((factor) => factor.factor_type === "totp" && factor.status === "verified"));

/** Where to type the code from the phone, and where to go after that. */
export const codePath = (next: string) => `/sign-in/code?next=${encodeURIComponent(safeNextPath(next))}`;

/**
 * Turn a ?next= value into a path on this site, so a crafted sign-in link can't send
 * someone to another domain after they sign in.
 */
export function safeNextPath(value: string | null | undefined, fallback = HOME_PATH): string {
  if (!value || !value.startsWith("/")) return fallback;
  try {
    const base = "http://landswell.invalid";
    const url = new URL(value, base);
    if (url.origin !== base) return fallback;
    if (url.pathname === "/sign-in" || url.pathname.startsWith("/sign-in/") || url.pathname.startsWith("/auth/")) return fallback;
    return `${url.pathname}${url.search}${url.hash}`;
  } catch {
    return fallback;
  }
}
