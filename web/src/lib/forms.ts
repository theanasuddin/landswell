import type { EmployerForm, FormField, QuestionInput, RecordedAnswer, WrittenText, WrittenTexts } from "@/lib/api/client";

/** One question fits on a line. What's longer is a form, or a part of one. */
export function looksLikeAForm(text: string): boolean {
  const lines = text.split("\n").filter((line) => line.trim());
  return lines.length > 1 || text.trim().length > MOST_ASKED;
}

export const MOST_ASKED = 1_000;
const ANYTHING_ELSE = /^(?:is there )?(?:anything else|additional|further|other (?:information|comments?)|comments?|lisätieto|övrig)/i;

/** What they'd want answered: all that a model can write, unless the form can do without it. */
export function isWanted({ part, added, required, kind, question }: FormField): boolean {
  if (part !== "write" || added) return false;
  return required ?? (kind === "long" && !ANYTHING_ELSE.test(question));
}

export function isOpen({ part, added }: FormField): boolean {
  return !added && (part === "write" || part === "you");
}

/** "a CV and, if you like, a cover letter": the papers that a form takes. */
export function papersIn({ cv, letter, files }: Pick<EmployerForm, "cv" | "letter" | "files">): string | null {
  const papers = [
    cv && `a CV${cv === "optional" ? " (optional)" : ""}`,
    letter && `a cover letter${letter === "optional" ? " (optional)" : ""}`,
    ...files.map((file) => `“${file}”`),
  ].filter((each): each is string => Boolean(each));
  if (!papers.length) return null;
  const last = papers.pop()!;
  return papers.length ? `${papers.join(", ")} and ${last}` : last;
}

/** What gets sent for a question they picked. */
export function asInput({ question, room }: { question: string; room: string }): QuestionInput {
  const most = Number(room);
  return {
    question: question.trim().slice(0, MOST_ASKED),
    max_chars: room && Number.isFinite(most) ? Math.min(Math.max(Math.round(most), 20), 10_000) : null,
  };
}

/** A question that a model can answer as it stands. For the others it takes something that only
 * the person knows, or they've answered them before. */
export function canBeWritten(text: WrittenText): boolean {
  return !text.body && !text.only_you && !text.asks && !text.earlier && text.status !== "writing";
}

/** A question, and how many characters there are for the answer. */
export type Asked = Pick<WrittenText, "question"> & { max_chars?: number | null };

/** What the demo has for a question: an answer that a model wrote before, if it fits. */
export function recordingOf(
  { recorded_answers: recorded }: Pick<WrittenTexts, "recorded_answers">,
  { question, max_chars: room }: Asked,
): RecordedAnswer | undefined {
  return recorded?.find((each) => each.question === question && each.chars <= (room ?? each.chars));
}
