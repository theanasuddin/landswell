"use client";

import { LoaderCircle, Pencil, PenLine, Plus } from "lucide-react";
import { useId, useState, type FormEvent, type ReactNode } from "react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { ModelButton } from "@/components/models/model-button";
import { Button } from "@/components/ui/button";
import { CheckNote } from "@/components/ui/check-note";
import { CopyButton } from "@/components/ui/copy-button";
import { Field, Input, Textarea } from "@/components/ui/field";
import { Fold } from "@/components/ui/fold";
import { Problem } from "@/components/ui/problem";
import { countOf } from "@/lib/agent";
import type { EmployerForm, FormField, WrittenTexts } from "@/lib/api/client";
import { useAddQuestions, useAnswerAll } from "@/lib/api/forms";
import { asInput, canBeWritten, isOpen, isWanted, MOST_ASKED, papersIn } from "@/lib/forms";

import { useCanAnswer } from "./use-can-answer";

interface Picked {
  question: string;
  room: string;
  ticked: boolean;
}

/** Some employers want to hear from the person alone. */
export function ByHandNote({ said }: { said: string }) {
  return (
    <p>
      <CheckNote className="text-sm!">
        Their form says: “{said}” So write these answers yourself. The checks still look for typos and count the
        characters.
      </CheckNote>
    </p>
  );
}

/** One question of the form, to take or to leave. */
function Question({
  field,
  picked,
  onChange,
}: {
  field: FormField;
  picked: Picked;
  onChange: (changes: Partial<Picked>) => void;
}) {
  const id = useId();
  const [editing, setEditing] = useState(false);
  const facts = [
    picked.room ? `up to ${Number(picked.room).toLocaleString("en")} characters` : null,
    field.required === false ? "optional" : null,
    field.why ? "only you can answer" : null,
  ].filter(Boolean);
  return (
    <li className="py-3 first:pt-0 last:pb-0">
      <div className="flex items-start gap-3">
        <input
          id={id}
          type="checkbox"
          checked={picked.ticked}
          onChange={(event) => onChange({ ticked: event.target.checked })}
          className="mt-1 size-4 shrink-0 accent-accent-fill"
        />
        <label htmlFor={id} className="min-w-0 flex-1 cursor-pointer text-sm leading-relaxed text-fg [overflow-wrap:anywhere]">
          {picked.question}
          {facts.length ? <span className="block text-xs text-fg-muted">{facts.join(", ")}</span> : null}
        </label>
        <Button
          size="icon"
          variant="ghost"
          aria-expanded={editing}
          aria-label={`Change: ${picked.question}`}
          onClick={() => setEditing(!editing)}
        >
          <Pencil aria-hidden="true" />
        </Button>
      </div>
      {editing ? (
        <div className="mt-3 space-y-3 sm:pl-7">
          <Field id={`${id}-question`} label="The question">
            <Textarea
              id={`${id}-question`}
              value={picked.question}
              maxLength={MOST_ASKED}
              onChange={(event) => onChange({ question: event.target.value })}
              className="min-h-16! field-sizing-content"
            />
          </Field>
          <Field id={`${id}-room`} label="Room for the answer, in characters">
            <Input
              id={`${id}-room`}
              type="number"
              inputMode="numeric"
              min={20}
              max={10_000}
              value={picked.room}
              placeholder="500"
              onChange={(event) => onChange({ room: event.target.value })}
              className="w-28!"
            />
          </Field>
        </div>
      ) : null}
    </li>
  );
}

/** What there is to fill in that nobody has to write. */
function Rest({ fields, onWrite }: { fields: FormField[]; onWrite?: (field: FormField) => void }) {
  return (
    <ul className="divide-y divide-line text-sm leading-relaxed">
      {fields.map((field) => (
        <li key={field.question} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 py-3 first:pt-0 last:pb-0">
          <div className="min-w-0 flex-1 basis-32 [overflow-wrap:anywhere]">
            <p className="text-fg-muted">{field.question}</p>
            {field.part === "details" ? (
              <p className="text-fg">{field.yours ?? "Your profile doesn't say."}</p>
            ) : field.options.length ? (
              <p className="text-fg">{field.options.slice(0, 6).join(" / ")}{field.options.length > 6 ? " …" : ""}</p>
            ) : null}
          </div>
          {field.yours ? <CopyButton text={field.yours} /> : null}
          {field.part === "pick" && onWrite ? (
            <Button size="sm" variant="ghost" onClick={() => onWrite(field)}>
              I can write here
            </Button>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

/** What a form asks, sorted by who can answer it. They pick the questions, and a model answers one
 * after the other. */
export function FormQuestions({
  applicationId,
  form,
  texts,
  pasted,
  actions,
  onAdded,
}: {
  applicationId: string;
  form: EmployerForm;
  texts: WrittenTexts;
  /** They copied it, so we may have got something wrong. */
  pasted?: boolean;
  /** More buttons beside the one that adds the questions. */
  actions?: ReactNode;
  onAdded?: () => void;
}) {
  const [changes, setChanges] = useState<Record<string, Partial<Picked>>>({});
  const [alsoWritten, setAlsoWritten] = useState<string[]>([]);
  const add = useAddQuestions(applicationId);
  const answerAll = useAnswerAll(applicationId);
  const inDemo = useInDemo();
  const canAnswer = useCanAnswer(texts);

  const isOne = (field: FormField) => isOpen(field) || (!field.added && alsoWritten.includes(field.question));
  const open = form.fields.filter(isOne);
  const rest = form.fields.filter((field) => !field.added && !isOne(field));
  const picked = (field: FormField): Picked => ({
    question: field.question,
    room: field.max_chars ? String(field.max_chars) : "",
    ticked: isWanted(field) || alsoWritten.includes(field.question),
    ...changes[field.question],
  });
  const chosen = open.filter((field) => picked(field).ticked && picked(field).question.trim().length > 1);
  const papers = papersIn(form);
  const toWrite = form.by_hand
    ? 0
    : chosen.filter((field) => field.part !== "you" && canAnswer(asInput(picked(field)))).length;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!chosen.length || add.isPending) return;
    const questions = chosen.map((field) => asInput(picked(field)));
    add.mutate(questions, {
      onSuccess: ({ answers, answers_left: left }) => {
        onAdded?.();
        const asked = new Set(questions.map(({ question }) => question));
        const ready = answers.filter(
          (text) => asked.has(text.question ?? "") && canBeWritten(text) && canAnswer(text),
        );
        if (toWrite && ready.length) answerAll.mutate(ready.slice(0, left).map(({ id }) => id));
      },
    });
  }

  return (
    <form onSubmit={submit} className="space-y-5">
      {pasted && form.by_hand ? <ByHandNote said={form.by_hand} /> : null}
      {open.length ? (
        <ul className="divide-y divide-line">
          {open.map((field) => (
            <Question
              key={field.question}
              field={field}
              picked={picked(field)}
              onChange={(more) =>
                setChanges((known) => ({ ...known, [field.question]: { ...known[field.question], ...more } }))
              }
            />
          ))}
        </ul>
      ) : (
        <p className="text-sm leading-relaxed text-fg-muted">
          {pasted
            ? "We found no question in there that takes an answer in writing. Try to paste them with one on each line."
            : "There's nothing left to write in it."}
        </p>
      )}
      {open.length ? (
        <div className="flex flex-wrap items-center gap-2">
          <Button type="submit" size="sm" disabled={!chosen.length || add.isPending}>
            {add.isPending ? (
              <LoaderCircle className="animate-spin" aria-hidden="true" />
            ) : toWrite ? (
              <PenLine aria-hidden="true" />
            ) : (
              <Plus aria-hidden="true" />
            )}
            {chosen.length ? `${toWrite ? "Answer" : "Add"} ${countOf(chosen.length, "question")}` : "Tick a question"}
          </Button>
          {toWrite ? <ModelButton kind="writing" /> : null}
          {actions}
        </div>
      ) : actions ? (
        <div className="flex flex-wrap gap-2">{actions}</div>
      ) : null}
      {inDemo && toWrite ? (
        <p className="text-sm leading-relaxed text-fg-muted">
          The demo asks no models, so you&apos;ll watch recordings of one. It had this ad and Mira&apos;s profile to go
          by.
        </p>
      ) : null}
      {toWrite > texts.answers_left ? (
        <p className="text-sm leading-relaxed text-fg-muted">
          You have {countOf(texts.answers_left, "answer")} left today. The other questions wait here.
        </p>
      ) : null}
      <Problem error={add.error} />
      {papers ? <p className="text-sm leading-relaxed text-fg-muted">It takes {papers}.</p> : null}
      {rest.length ? (
        <Fold className="text-sm" label={`What you pick or fill in there (${rest.length})`}>
          <Rest
            fields={rest}
            onWrite={pasted ? (field) => setAlsoWritten((known) => [...known, field.question]) : undefined}
          />
        </Fold>
      ) : null}
    </form>
  );
}
