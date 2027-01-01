import type { AdWishes, CheckedSentence, LetterFrame, LetterLength, WrittenText } from "@/lib/api/client";

export const LENGTHS: { value: LetterLength; label: string }[] = [
  { value: "page", label: "A full page" },
  { value: "usual", label: "Three quarters of a page" },
  { value: "short", label: "Two short paragraphs" },
];

/** How long the next one should be. An ad that wants to read a lot counts more than the usual length
 * of a letter that's there, and less than a short one, which somebody asked for. */
export function lengthToStart(wishes: Pick<AdWishes, "length">, letter: Pick<WrittenText, "length"> | null): LetterLength {
  if (letter && letter.length !== "usual") return letter.length;
  return wishes.length;
}

/** What the ad asks that no model hears or answers. */
export function leftToThem({ say, pay, start }: Pick<AdWishes, "say" | "pay" | "start">): string | null {
  const asked = [pay && "what you'd like to earn", start && "when you could start"].filter(Boolean);
  if (!asked.length) return null;
  const asks = say.length ? "also asks" : "asks";
  return `The ad ${asks} ${asked.join(" and ")}. A draft leaves that to you, and you can add it as a paragraph of your own.`;
}

/** What stands around a letter on its page. */
export function frameSays(frame: LetterFrame): string {
  const subject = frame.subject || frame.usual_subject;
  const address = (frame.address.length ? frame.address : frame.usual_address).join(", ");
  return [
    `On the page it's headed “${subject}”${address ? ` and addressed to ${address}` : ""}.`,
    frame.own ? "Your own paragraph comes before the goodbye." : null,
    frame.lists_files ? "At the foot it names what goes along." : null,
  ]
    .filter(Boolean)
    .join(" ");
}

/** A claim that nothing backs up, and that the person hasn't vouched for. */
export function isInDoubt({ doubts, vouched }: Pick<CheckedSentence, "doubts" | "vouched">): boolean {
  return doubts.length > 0 && !vouched;
}

/** Something that sounds like a machine wrote it, and that the person hasn't kept. */
export function couldBePlainer({ habits, kept }: Pick<CheckedSentence, "habits" | "kept">): boolean {
  return habits.length > 0 && !kept;
}

/** A word in it looks like a typo, and the person hasn't kept the sentence. */
export function isMisspelt({ typos, kept }: Pick<CheckedSentence, "typos" | "kept">): boolean {
  return typos.length > 0 && !kept;
}

export function isOpen(sentence: CheckedSentence): boolean {
  return isInDoubt(sentence) || couldBePlainer(sentence) || isMisspelt(sentence);
}

/** The sentences that were checked, in order. The greeting and the end aren't among them. */
export function checkedSentences({ lines }: Pick<WrittenText, "lines">): CheckedSentence[] {
  return lines.filter(({ kind }) => kind === "text").flatMap(({ sentences }) => sentences);
}

/** The place of the next sentence that needs a look, starting at `from` and going round. */
export function nextOpen(sentences: CheckedSentence[], from = 0): number | null {
  const open = sentences.flatMap((sentence, place) => (isOpen(sentence) ? [place] : []));
  return open.find((place) => place >= from) ?? open[0] ?? null;
}

type OpenCounts = Pick<WrittenText, "in_doubt" | "could_be_plainer" | "misspelt">;

/** How many things there are to settle. */
export function countOpen({ in_doubt, could_be_plainer, misspelt }: OpenCounts): number {
  return in_doubt + could_be_plainer + misspelt;
}

/** "2 sentences say more than your profile or the ad, 1 sounds like a machine wrote it, and 1 has a
 * typo." An open application has no ad. */
export function openLabel({ in_doubt, could_be_plainer, misspelt }: OpenCounts, withoutAnAd = false): string {
  const known = `more than your profile or ${withoutAnAd ? "what's known about them" : "the ad"}`;
  const said = [
    { count: in_doubt, one: `says ${known}`, more: `say ${known}` },
    { count: could_be_plainer, one: "sounds like a machine wrote it", more: "sound like a machine wrote them" },
    { count: misspelt, one: "has a typo", more: "have a typo" },
  ]
    .filter(({ count }) => count)
    .map(({ count, one, more }, index) => {
      const sentences = index ? "" : count === 1 ? " sentence" : " sentences";
      return `${count}${sentences} ${count === 1 ? one : more}`;
    });
  const last = said.pop() ?? "";
  return said.length ? `${said.join(", ")}, and ${last}.` : `${last}.`;
}

/** Words the way the API counts them, for a text that's still being typed. */
export function countWords(text: string): number {
  return text.match(/[\p{L}\p{N}_]+(?:[-'\u2019./+#&]+[\p{L}\p{N}_]+)*[+#]*/gu)?.length ?? 0;
}

/** Characters the way the API and most forms count them, spaces included. */
export function countChars(text: string): number {
  return Array.from(text.trim()).length;
}

/** "412 of 500 characters", or "512 characters, 12 more than the form takes". */
export function charsLabel(chars: number, most: number | null): string {
  const count = (of: number) => of.toLocaleString("en");
  const characters = most === 1 || (most === null && chars === 1) ? "character" : "characters";
  if (most === null) return `${count(chars)} ${characters}`;
  if (chars > most) return `${count(chars)} characters, ${count(chars - most)} more than the form takes`;
  return `${count(chars)} of ${count(most)} characters`;
}

/** The lines of a text, each with the place of its first sentence among those that were checked. */
export function placedLines({ lines }: Pick<WrittenText, "lines">): { line: WrittenText["lines"][number]; first: number }[] {
  let next = 0;
  return lines.map((line) => {
    const first = next;
    if (line.kind === "text") next += line.sentences.length;
    return { line, first };
  });
}
