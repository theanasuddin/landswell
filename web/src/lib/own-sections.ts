import type { OwnEntry, OwnSection, OwnSectionInput, ProfileItemInput } from "@/lib/api/client";
import type { EditableItem } from "@/lib/profile";

/** What people add most often, and how to tell that they have it, in any of our languages. */
const COMMON = [
  { heading: "Interests", like: /interest|hobb|harrast|kiinnost|vapaa-aika|intress|fritid|interess/i },
  { heading: "References", like: /\brefer|suosittel/i },
];

/** The common headings that aren't there yet. */
export function headingsToAdd(taken: string[]): string[] {
  return COMMON.filter(({ like }) => !taken.some((heading) => like.test(heading))).map(({ heading }) => heading);
}

/** What to write under a heading like this one. */
export function hintFor(heading: string): string {
  const [interests, references] = COMMON.map(({ like }) => like.test(heading));
  if (references) {
    return "One line for each person: name, title, employer and how to reach them. Ask them first. Many employers only want this after an interview, so \u201cAvailable on request\u201d is enough, too.";
  }
  if (interests) return "One line is enough. Keep to what says something about you as a colleague.";
  return "One line for each thing. What has a place and dates goes in after you save this.";
}

/** Whether something under this heading could have a place and dates, such as a seat on a board. */
export function couldHaveDates(heading: string): boolean {
  return !COMMON.some(({ like }) => like.test(heading));
}

const NO_DETAILS = {
  organization: null,
  location: null,
  start_date: null,
  end_date: null,
  is_current: false,
  url: null,
};

/** In the shape of the other entries, so the same list and form can show it. */
export function toOwnItem({
  heading,
  lines,
  entries = [],
  on_cv,
  key,
}: Omit<OwnSectionInput, "entries"> & Partial<OwnSection>): EditableItem {
  return { ...NO_DETAILS, title: heading, highlights: lines, entries, on_cv, key };
}

export function toOwnSection({ title, highlights, entries = [], on_cv }: EditableItem): OwnSectionInput {
  return { heading: title, lines: highlights, entries, on_cv };
}

/** An entry as the API wants it: whether it's on the CV is said once, for its whole section. */
export function toOwnEntry(item: ProfileItemInput): OwnEntry {
  const { title, organization, location, start_date, end_date, is_current, url, highlights } = item;
  return { title, organization, location, start_date, end_date, is_current, url, highlights };
}
