import type { AskedFor } from "@/lib/api/numbers";

/** "27%". Less than one in a hundred is still something. */
export function share(part: number, whole: number): string {
  if (!whole || !part) return "0%";
  return part / whole < 0.01 ? "under 1%" : `${Math.round((part / whole) * 100)}%`;
}

export const euros = (amount: number): string => `€${amount.toLocaleString("en")}`;

/** "€5,200 to €6,200" */
export function payRange({ low, high }: NonNullable<AskedFor["pay"]>): string {
  return low === high ? euros(low) : `${euros(low)} to ${euros(high)}`;
}

/** "44 open jobs at 13 employers" */
export function whereFrom({ jobs, employers }: Pick<AskedFor, "jobs" | "employers">): string {
  const counted = (count: number, one: string) => `${count.toLocaleString("en")} ${one}${count === 1 ? "" : "s"}`;
  return `${counted(jobs, "open job")} at ${counted(employers, "employer")}`;
}

/** "32% need it, and for 9% it's a plus" */
export function finnishSentence({ finnish: { needed, plus }, jobs }: Pick<AskedFor, "finnish" | "jobs">): string {
  if (!needed && !plus) return "None of them asks for it";
  if (!plus) return `${share(needed, jobs)} need it`;
  if (!needed) return `None needs it, and for ${share(plus, jobs)} it's a plus`;
  return `${share(needed, jobs)} need it, and for ${share(plus, jobs)} it's a plus`;
}

/** "2 January 2027 at 06:05", on a clock in Helsinki. */
export function countedAt(moment: string): string {
  const said = (options: Intl.DateTimeFormatOptions) =>
    new Date(moment).toLocaleString("en-GB", { timeZone: "Europe/Helsinki", ...options });
  const day = said({ day: "numeric", month: "long", year: "numeric" });
  return `${day} at ${said({ hour: "2-digit", minute: "2-digit" })}`;
}
