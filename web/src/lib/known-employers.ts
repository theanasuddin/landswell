import type { EmployerNote, EmployerSource, KnownEmployer, SourceLine } from "@/lib/api/client";
import { dateLabel, isoDay, pastPhrase } from "@/lib/applications";

type Topic = EmployerNote["about"];

/** What each kind of note is called, in the order they're shown. */
const TOPICS: Record<Topic, string> = {
  does: "What they do",
  customers: "Who they do it for",
  news: "What's new",
  ways: "How they work",
  tech: "What they work with",
  team: "The people",
  numbers: "In numbers",
  other: "Also",
};

export function employerHref(key: string): string {
  return `/employers/${key}`;
}

export function notesByTopic(notes: EmployerNote[]): { about: Topic; name: string; notes: EmployerNote[] }[] {
  return (Object.keys(TOPICS) as Topic[])
    .map((about) => ({ about, name: TOPICS[about], notes: notes.filter((note) => note.about === about) }))
    .filter((topic) => topic.notes.length);
}

/** "today" or "on 3 Nov" for a moment. */
export function dayPhrase(iso: string): string {
  return pastPhrase(isoDay(new Date(iso)));
}

/** "published on 3 Nov 2026", or when it was read if the page doesn't say. */
export function whenSaid({ published_on, read_at }: Pick<EmployerSource, "published_on" | "read_at">): string {
  return published_on ? `published on ${dateLabel(published_on)}` : `read ${dayPhrase(read_at)}`;
}

/** The notes without those from the register. What that says stands below the name. */
export function notesOf({ notes, sources }: Pick<KnownEmployer, "notes" | "sources">): EmployerNote[] {
  const register = new Set(sources.filter(({ kind }) => kind === "register").map(({ id }) => id));
  return notes.filter((note) => !register.has(note.source_id));
}

/** Those that a letter can use. */
export function usableNotes(known: Pick<KnownEmployer, "notes" | "sources">): EmployerNote[] {
  return notesOf(known).filter((note) => !note.struck);
}

/** The few that say most, one of each kind while there are. */
export function bestNotes(known: Pick<KnownEmployer, "notes" | "sources">, most: number): EmployerNote[] {
  const topics = notesByTopic(usableNotes(known)).map(({ notes }) => notes);
  const rounds = Array.from({ length: most }, (_, round) => topics.flatMap((notes) => notes[round] ?? []));
  return rounds.flat().slice(0, most);
}

/** The lines behind a sentence come from the ad or from what's known about the employer. */
export function fromTheAd({ where }: SourceLine): boolean {
  return where !== "Your own notes" && !where?.startsWith("From ");
}

const TROUBLES: Record<NonNullable<NonNullable<KnownEmployer["registered"]>["trouble"]>, string> = {
  bankruptcy: "The business register says that they've been declared bankrupt.",
  liquidation: "The business register says that the company is being wound up.",
  restructuring: "The business register says that they're in restructuring because of debts.",
};

/** Something to know before one applies. It never goes into a letter. */
export function troubleOf({ registered }: Pick<KnownEmployer, "registered">): string | null {
  return registered?.trouble ? TROUBLES[registered.trouble] : null;
}

/** "In the business register since 2014, as Example Oy" */
export function registerPhrase({ name, since }: NonNullable<KnownEmployer["registered"]>, known: string): string {
  const year = since ? ` since ${since.slice(0, 4)}` : "";
  return `In the business register${year}${name === known ? "" : ` as ${name}`}`;
}

/** The one in the demo that has notes. */
export const KNOWN_IN_DEMO = { key: "kaarnavene-labs", name: "Kaarnavene Labs" };

/** What can go in as a file about an employer. */
export const EMPLOYER_FILES = ".pdf,.docx,.txt,.md,.html,.htm,.eml";
