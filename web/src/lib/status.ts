import type { Schemas } from "@/lib/api/client";
import { joined } from "@/lib/attachments";

export type Status = Schemas["StatusOut"];
export type Service = Schemas["ServiceOut"];
type Key = Service["key"];
type State = Service["state"];

export const STATE_WORDS: Record<State, string> = { fine: "Works", partly: "Works in part", out: "Out" };

/** What each one did last, before "5 minutes ago". */
export const LAST: Record<Key, string> = {
  scheduler: "Last round",
  sign_in: "Last answer",
  boards: "Last read",
  sites: "Last read",
  models: "Last answer",
  emails: "Last one sent",
  copies: "Last one made",
};

const capital = (words: string) => words.charAt(0).toUpperCase() + words.slice(1);
/** "employers' job boards and emails" */
const named = (services: Service[]) =>
  joined(services.map(({ name }) => name.charAt(0).toLowerCase() + name.slice(1)));

/** The line on top, and what it's about. */
export function headline(services: Service[]): { state: State; title: string; about: string } {
  const out = services.filter((service) => service.state === "out");
  if (out.length) return { state: "out", title: "Not everything works right now", about: `${capital(named(out))}: out.` };
  const partly = services.filter((service) => service.state === "partly");
  if (partly.length) {
    return { state: "partly", title: "Almost everything works", about: `${capital(named(partly))}: only in part.` };
  }
  return { state: "fine", title: "Everything works", about: "The page looks again every minute." };
}

/** "99%", and "100%" only when nothing was missed. */
export const percent = (share: number) => `${share >= 1 ? 100 : Math.floor(share * 100)}%`;

/** "99% of the time in 21 days", for the days that we know of. */
export function inAll(service: Service): string | null {
  const known = service.days.flatMap(({ share }) => (share === null ? [] : [share]));
  if (!known.length) return null;
  const share = known.reduce((sum, one) => sum + one, 0) / known.length;
  return `${percent(share)} of the time ${known.length === 1 ? "today" : `in ${known.length} days`}`;
}

/** "14 January: worked 50% of the time." */
export function dayWords({ day, share }: Service["days"][number]): string {
  const date = new Date(`${day}T12:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "long" });
  if (share === null) return `${date}: we didn't look yet`;
  if (share >= 1) return `${date}: worked all the time`;
  return share === 0 ? `${date}: out` : `${date}: worked ${percent(share)} of the time`;
}
