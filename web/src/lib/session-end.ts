import { ApiError } from "@/lib/api/errors";
import { sayGoodbye, signOut } from "@/lib/auth";
import { demoToken, endDemo } from "@/lib/demo";
import { startLeaving } from "@/lib/leaving";
import { codePath } from "@/lib/redirect";

/**
 * Leads people away from a page that has nothing for them any more. When a session ends, all
 * requests of the page fail together, and only the first of them decides where to go.
 */
export function leaveWhenOver(error: unknown): void {
  if (!(error instanceof ApiError)) return;
  const codeMissing = error.code === "second_step";
  if ((error.status !== 401 && !codeMissing) || !startLeaving()) return;

  if (demoToken()) {
    endDemo();
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a full load clears the copy's data
    window.location.assign("/demo?over=1");
    return;
  }
  if (error.code === "account_deleted") {
    // In another window or on another device. The sign-in page would send them back here for
    // as long as their old token is good.
    void sayGoodbye();
    return;
  }
  const next = `${window.location.pathname}${window.location.search}`;
  if (codeMissing) {
    window.location.assign(codePath(next));
    return;
  }
  if (error.code === "signed_out") {
    // On another device, and this browser still has a token that looks good.
    void signOut(next);
    return;
  }
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- a full load clears data cached for the old session
  window.location.assign(`/sign-in?next=${encodeURIComponent(next)}&reason=expired`);
}
