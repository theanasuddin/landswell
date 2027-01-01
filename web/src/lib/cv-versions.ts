import type { CvForJob, CvVersion, CvVersions } from "@/lib/api/client";

/** How many kinds of work the form shows before someone asks for the others. */
export const FIRST_KINDS = 8;
export const LONGEST_NAME = 60;

type Start = CvForJob["start"];

export function versionHref(id: string): string {
  return `/documents/versions/${id}`;
}

/** The version that a CV begins from. Nothing when it's their profile. */
export function startOf({ version, versions }: Start): Start["versions"][number] | undefined {
  return versions.find(({ id }) => id === version);
}

export function fittingOf({ fitting, versions }: Start): Start["versions"][number] | undefined {
  return versions.find(({ id }) => id === fitting);
}

/** "data engineering, analytics and AI and machine learning", in the order they're offered in. */
export function workLabel(roles: string[], work: CvVersions["work"]): string {
  const names = work.filter(({ value }) => roles.includes(value)).map(({ label }) => inASentence(label));
  return names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : (names[0] ?? "");
}

/** "Data engineering" is written small in a sentence, and "AI" and "IT" aren't. */
function inASentence(label: string): string {
  return /^[A-Z]{2}/.test(label) ? label : label.charAt(0).toLowerCase() + label.slice(1);
}

/** What a list says about a version. */
export function usedLabel({ used_by: used }: Pick<CvVersion, "used_by">): string {
  if (!used) return "no application starts from it yet";
  return used === 1 ? "one application starts from it" : `${used} applications start from it`;
}

/** A name to begin with: "Data engineering jobs". */
export function nameFor(roles: string[], { work, items }: CvVersions): string {
  const label = work.find(({ value }) => value === roles[0])?.label;
  const name = label ? `${label} jobs` : "";
  return items.some((version) => version.name.toLowerCase() === name.toLowerCase()) ? "" : name;
}
