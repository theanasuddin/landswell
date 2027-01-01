import type { AttachmentKind, Pack, PackInput, PackPart, SheetKind, Wanted } from "@/lib/api/client";
import { joined } from "@/lib/attachments";
import { inPages } from "@/lib/design";
import { languageName } from "@/lib/languages";

/** What goes out with an application: the letter, the CV and some documents. */

const NAMES: Record<Wanted, string> = {
  cv: "a CV",
  letter: "a cover letter",
  work_sample: "samples of your work",
  transcript: "a transcript of records",
  diploma: "a degree certificate",
  work_certificate: "work certificates",
  certificate: "certificates",
  reference: "references",
  statement: "a text of your own",
};
/** Words of ours for what an English ad names. Others stand there the way the ad has them. */
const ENGLISH = /^(?:list|personal|publication|research|statement|teaching)\b/i;

/** What a document is that someone adds because the ad asks for it. Certificates in general can be
 * several things. */
export const KIND_OF: Partial<Record<Wanted, AttachmentKind>> = {
  work_sample: "work_sample",
  transcript: "transcript",
  diploma: "diploma",
  work_certificate: "work_certificate",
  reference: "reference",
  statement: "statement",
};

/** What someone can make here when the ad asks for it. */
export const MADE_HERE: Partial<Record<Wanted, { kind: SheetKind; button: string }>> = {
  reference: { kind: "references", button: "Make a list" },
  work_sample: { kind: "projects", button: "Make a project sheet" },
  statement: { kind: "statement", button: "Write it here" },
};

export function nameOf({ what, named }: { what: Wanted; named: string }): string {
  if (what === "letter" && /motivation/i.test(named)) return "a motivation letter";
  if (what !== "statement" || !named) return NAMES[what];
  return ENGLISH.test(named) ? `a ${named.toLowerCase()}` : `“${named}”`;
}

/** What the ad says about documents. An open application has no ad. */
export function askedFor({ asked, no_letter, one_file, written }: Pack, withoutAnAd = false): string {
  const names = (optional: boolean) =>
    joined(
      asked
        .filter((ask) => ask.optional === optional)
        .map(({ most_pages: most, ...ask }) => `${nameOf(ask)}${most ? ` of ${inPages(most)} at most` : ""}`),
    );
  const must = names(false);
  const may = names(true);
  const how = joined([
    ...(written ? [`in ${languageName(written)}`] : []),
    ...(one_file ? ["in one file"] : []),
  ]);
  const said = [
    must && `asks for ${must}${how && `, ${how}`}.`,
    may && `says you can add ${may}.`,
    no_letter && "can do without a cover letter.",
    how && !must && `wants everything ${how}.`,
  ].filter(Boolean);
  if (withoutAnAd) return "Nobody has asked for anything, and a letter and a CV are what employers expect.";
  if (!said.length) return "The ad names no documents. A letter and a CV are what employers expect then.";
  return said.map((each, index) => `${index ? "It" : "The ad"} ${each}`).join(" ");
}

/** The sentences of the ad behind that, each of them once. */
export function linesOf({ asked, no_letter, one_file, written_line }: Pack): string[] {
  const lines = [...asked.map(({ line }) => line), no_letter, one_file, written_line];
  return [...new Set(lines.filter((line) => line !== null))];
}

export const isDocument = ({ key }: Pick<PackPart, "key">) => key !== "letter" && key !== "cv";

/** Those that go first, and the rest. */
export function inTwo(parts: PackPart[], goesFirst: (part: PackPart) => boolean): [PackPart[], PackPart[]] {
  return [parts.filter(goesFirst), parts.filter((part) => !goesFirst(part))];
}

const those = (parts: PackPart[], which: "chosen" | "suggested"): PackInput => {
  const keys = parts.filter((part) => part[which]);
  return {
    letter: keys.some(({ key }) => key === "letter"),
    cv: keys.some(({ key }) => key === "cv"),
    attachments: keys.filter(isDocument).map(({ key }) => key),
  };
};

/** What's picked, the way the API wants to hear it. */
export const pickedIn = ({ parts }: Pack) => those(parts, "chosen");
export const suggestedIn = ({ parts }: Pack) => those(parts, "suggested");

export function isPicked(picked: PackInput, key: string): boolean {
  return key === "letter" || key === "cv" ? picked[key] : picked.attachments.includes(key);
}

export function toggled(picked: PackInput, key: string, on: boolean): PackInput {
  if (key === "letter" || key === "cv") return { ...picked, [key]: on };
  const others = picked.attachments.filter((id) => id !== key);
  return { ...picked, attachments: on ? [...others, key] : others };
}

export function samePicks(one: PackInput, other: PackInput): boolean {
  return (
    one.letter === other.letter &&
    one.cv === other.cv &&
    one.attachments.length === other.attachments.length &&
    one.attachments.every((id) => other.attachments.includes(id))
  );
}
