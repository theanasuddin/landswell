import { countOf } from "@/lib/agent";
import type { ApplicationDetail, OpenApplicationInput, WorkChoices } from "@/lib/api/client";

/** How many kinds of work there are to pick from before someone asks for the others. */
export const FIRST_KINDS = 8;

type Unasked = NonNullable<ApplicationDetail["unasked"]>;

/** What someone is filling in. */
export type Wish = { role: OpenApplicationInput["role"] | null; title: string; location: string };

export const NO_WISH: Wish = { role: null, title: "", location: "" };

/** Ready to send, or null without a kind of work. */
export function asInput({ role, title, location }: Wish): OpenApplicationInput | null {
  return role === null ? null : { role, title: title.trim() || null, location: location.trim() || null };
}

/** The page for a new open application, with the employer filled in when it's known. */
export function openApplicationHref(company?: string): string {
  return `/applications/open${company ? `?${new URLSearchParams({ to: company })}` : ""}`;
}

/** What the title says when someone hasn't written one. */
export function labelOf(role: string, kinds: WorkChoices["kinds"]): string {
  return kinds.find(({ value }) => value === role)?.label ?? "";
}

/** Whose ads say what's asked for: "From their own 3 ads for work like this." */
export function whoSays({ by, ads }: Pick<Unasked, "by" | "ads">): string {
  if (by === "them") {
    return ads === 1
      ? "From an ad of theirs for work like this. Your CV and your letter put first what you have of it."
      : `From ${ads} ads of theirs for work like this. Your CV and your letter put first what you have of it.`;
  }
  return `From ${countOf(ads, "open job")} of this kind, as they have no such ad here. Your CV and your letter put first what you have of it.`;
}
