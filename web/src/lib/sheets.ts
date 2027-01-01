import type {
  ChosenProject,
  Pack,
  ProjectToPick,
  Referee,
  Sheet,
  SheetContent,
  SheetKind,
  Sheets,
  TextPart,
} from "@/lib/api/client";
import { MADE_HERE } from "@/lib/packs";

/** Documents that someone makes here besides a CV and letters. */

export const MOST_PEOPLE = 8;
export const MOST_PROJECTS = 12;
export const MOST_TOOLS = 12;
export const MOST_PARTS = 15;
export const LONGEST_TITLE = 120;
export const LONGEST_TEXT = 40_000;

/** Their page. `applicationId` is the one they were getting ready when they came there. */
export const sheetHref = (id: string, applicationId?: string) =>
  `/documents/sheets/${id}${applicationId ? `?for=${applicationId}` : ""}`;

export const SHEET_KINDS: { value: SheetKind; label: string; what: string }[] = [
  {
    value: "references",
    label: "List of references",
    what: "People who can speak for you, and how to reach them.",
  },
  {
    value: "projects",
    label: "Project sheet",
    what: "Your best work from your profile, with room to explain it.",
  },
  {
    value: "statement",
    label: "A text of your own",
    what: "A research plan, a personal statement, a short bio, or whatever else an employer wants to read.",
  },
];

/** What a text begins with: what they wrote already, or the headings that it usually has. */
export function begun(title: string, starts: Sheets["starts"], text?: string): SheetContent {
  const same = (one: string, other: string) => one.trim().toLowerCase() === other.trim().toLowerCase();
  const headings = text ? [] : (starts.find((start) => same(start.title, title))?.headings ?? []);
  const parts: TextPart[] = headings.map((heading) => ({ heading, text: "" }));
  return { kind: "statement", parts: parts.length ? parts : [{ heading: null, text: text ?? "" }] };
}

/** What the ad of its job says about it. */
export const askedOf = ({ kind, title }: Pick<Sheet, "kind" | "title">, pack: Pack | undefined) =>
  pack?.asked.find(
    ({ what, named }) =>
      MADE_HERE[what]?.kind === kind &&
      (kind !== "statement" || named.toLowerCase() === (title ?? "").trim().toLowerCase()),
  );

export const newPerson = (): Referee => ({
  name: "",
  role: null,
  company: null,
  knows: "",
  email: null,
  phone: null,
  agreed: false,
});

export const chosen = ({ key, name, tools }: ProjectToPick): ChosenProject => ({
  key,
  name,
  about: "",
  left_out: [],
  tools,
});

/** What it is on their profile now. A new date there gives it another key, so its name counts as
 * well. The API goes by the same rule. */
export function onProfile({ key, name }: ChosenProject, items: ProjectToPick[]): ProjectToPick | undefined {
  const named = items.filter((item) => item.name.toLowerCase() === name.toLowerCase());
  return items.find((item) => item.key === key) ?? (named.length === 1 ? named[0] : undefined);
}

/** The API's rules too. */
const EMAIL = /^[^\s@<>",;]+@[^\s@<>",;.]+(?:\.[^\s@<>",;.]+)+$/;
const PHONE = /^[+(\d][\d\s()./-]{5,}$/;

export type Wrong = Partial<Record<"name" | "email" | "phone", string>>;

/** What has to be put right before a list of references can be saved. */
export function wrongWith({ name, email, phone }: Referee): Wrong {
  return {
    ...(name.trim() ? {} : { name: "Say who it is." }),
    ...(!email?.trim() || EMAIL.test(email.trim()) ? {} : { email: "Write it like name@example.com." }),
    ...(!phone?.trim() || PHONE.test(phone.trim())
      ? {}
      : { phone: "Write it with digits, such as +358 40 123 4567." }),
  };
}
