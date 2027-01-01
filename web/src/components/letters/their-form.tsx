"use client";

import { useId, useState } from "react";

import { Fold } from "@/components/ui/fold";
import type { ApplicationDetail, JobForm, WrittenTexts } from "@/lib/api/client";
import { isOpen, papersIn } from "@/lib/forms";

import { FormQuestions } from "./form-questions";

/** What the employer's own form asks, when its job board lets us read it. */
export function TheirForm({
  application,
  found,
  texts,
}: {
  application: ApplicationDetail;
  found: JobForm;
  texts: WrittenTexts;
}) {
  const titleId = useId();
  // Once they've added some, the rest is there for whoever looks for it.
  const [begun, setBegun] = useState(false);
  const { form } = found;
  if (!form && !found.problem) return null;
  const { name } = application.job.company;
  const link = found.url ? (
    <a
      href={found.url}
      target="_blank"
      rel="noreferrer"
      className="font-medium text-accent-text underline-offset-4 hover:underline"
    >
      {found.board ?? "their page"}
    </a>
  ) : null;

  if (!form) {
    return (
      <p className="mb-6 text-sm leading-relaxed text-fg-muted">
        We couldn&apos;t read their form on {link}. Open it there, and paste its questions here.
      </p>
    );
  }
  const open = form.fields.filter(isOpen).length;
  const questions = <FormQuestions applicationId={application.id} form={form} texts={texts} onAdded={() => setBegun(true)} />;
  if (begun || form.fields.some(({ added }) => added)) {
    return open ? (
      <Fold className="mb-6 text-sm" label={`What else ${name} asks (${open})`}>
        <div className="rounded-lg p-4 ring-1 ring-line">{questions}</div>
      </Fold>
    ) : null;
  }
  const papers = papersIn(form);
  return (
    <section aria-labelledby={titleId} className="mb-8 space-y-4 rounded-lg p-4 ring-1 ring-line">
      <header className="space-y-1">
        <h3 id={titleId} className="font-medium leading-snug text-fg [overflow-wrap:anywhere]">
          {open ? `What ${name} asks` : `${name} asks for nothing in writing`}
        </h3>
        <p className="text-sm leading-relaxed text-fg-muted">
          {open ? "From their form" : `Their form takes ${papers ?? "your details"}, and no more words than that`}
          {link ? <> on {link}</> : null}.
          {open ? " Pick what you want to answer here." : ""}
        </p>
      </header>
      {questions}
    </section>
  );
}
