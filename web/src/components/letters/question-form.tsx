"use client";

import { LoaderCircle, PenLine, Search } from "lucide-react";
import { useId, useState, type FormEvent } from "react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { ModelButton } from "@/components/models/model-button";
import { Button } from "@/components/ui/button";
import { Field, Input, Textarea } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useWithoutAnAd } from "@/components/unasked/without-an-ad";
import { countOf, nextDay, timeLabel } from "@/lib/agent";
import type { WrittenTexts } from "@/lib/api/client";
import { useReadForm } from "@/lib/api/forms";
import { useAddQuestion, type WriteAnswer } from "@/lib/api/texts";
import { canBeWritten, looksLikeAForm } from "@/lib/forms";

import { FormQuestions } from "./form-questions";
import { useCanAnswer } from "./use-can-answer";

const FEWEST = 20;
const MOST = 10_000;
const LONGEST_FORM = 30_000;

/** A question from the form, or all of it. One question gets its answer at once, unless it takes
 * the person. From a form they pick first. */
export function QuestionForm({
  applicationId,
  texts,
  write,
  onCancel,
}: {
  applicationId: string;
  texts: WrittenTexts;
  write: WriteAnswer;
  onCancel?: () => void;
}) {
  const id = useId();
  const add = useAddQuestion(applicationId);
  const read = useReadForm(applicationId);
  const [question, setQuestion] = useState("");
  const [room, setRoom] = useState("");
  const { answers_left: left, answers_a_day: aDay } = texts;
  const canAnswer = useCanAnswer(texts);
  const inDemo = useInDemo();
  const sources = useWithoutAnAd() ? "the question and your profile" : "the question, the ad and your profile";
  const busy = add.isPending || write.isPending || read.isPending;
  const isForm = looksLikeAForm(question);

  function startOver() {
    setQuestion("");
    setRoom("");
    read.reset();
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!question.trim() || busy) return;
    write.reset();
    if (isForm) return read.mutate(question);
    add.mutate(
      { question: question.trim(), max_chars: room ? Number(room) : null },
      {
        onSuccess: (text) => {
          startOver();
          // For some it takes something they know before anyone can write.
          if (canBeWritten(text) && canAnswer(text)) write.mutate({ id: text.id, own_words: null });
        },
      },
    );
  }

  if (read.data) {
    return (
      <section aria-label="What you pasted" className="space-y-4 rounded-lg p-4 ring-1 ring-line">
        <p className="text-sm leading-relaxed text-fg-muted">
          {read.data.fields.length ? "This is what we found in what you pasted. Change what isn't right." : null}
        </p>
        <FormQuestions
          applicationId={applicationId}
          form={read.data}
          texts={texts}
          pasted
          onAdded={startOver}
          actions={
            <Button size="sm" variant="ghost" onClick={() => read.reset()}>
              Back to the text
            </Button>
          }
        />
      </section>
    );
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <Field
        id={`${id}-question`}
        label="A question from the form, or the whole form"
        hint="Copy everything on their page if you like. We take out the questions."
      >
        <Textarea
          id={`${id}-question`}
          aria-describedby={`${id}-question-hint`}
          value={question}
          maxLength={LONGEST_FORM}
          required
          placeholder="Tell us about a project you're proud of."
          onChange={(event) => setQuestion(event.target.value)}
          className="max-h-96 min-h-16! field-sizing-content"
        />
      </Field>
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
        {isForm ? null : (
          <Field id={`${id}-room`} label="Room for the answer, if the form says so">
            <div className="flex items-center gap-2 text-sm text-fg-muted">
              <Input
                id={`${id}-room`}
                type="number"
                inputMode="numeric"
                min={FEWEST}
                max={MOST}
                value={room}
                placeholder="500"
                onChange={(event) => setRoom(event.target.value)}
                className="w-24!"
              />
              characters
            </div>
          </Field>
        )}
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          {isForm ? null : <ModelButton kind="writing" />}
          {onCancel ? (
            <Button variant="ghost" onClick={onCancel}>
              Cancel
            </Button>
          ) : null}
          <Button type="submit" variant="secondary" disabled={!question.trim() || busy}>
            {busy ? (
              <LoaderCircle className="animate-spin" aria-hidden="true" />
            ) : isForm ? (
              <Search aria-hidden="true" />
            ) : (
              <PenLine aria-hidden="true" />
            )}
            {isForm ? "Find the questions" : inDemo ? "Add it" : "Answer it"}
          </Button>
        </div>
      </div>
      <Problem error={add.error ?? read.error ?? write.error} />
      <p className="text-xs leading-relaxed text-fg-muted">
        {isForm ? (
          "You see the questions first, and pick which ones to answer."
        ) : inDemo ? (
          <>
            With an account, a model writes it from {sources}. Here you type an answer yourself, and see what the checks
            make of it.
          </>
        ) : left ? (
          <>
            A model writes it from {sources}, and you check it. What only you can know, such as your salary request, stays
            with you. {countOf(left, "answer")} left today.
          </>
        ) : (
          <>
            You&apos;ve had today&apos;s {aDay} answers, so write this one yourself. You get {aDay} more at{" "}
            {timeLabel(nextDay())}.
          </>
        )}
      </p>
    </form>
  );
}
