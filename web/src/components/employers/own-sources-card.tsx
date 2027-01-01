"use client";

import { FileText, FileUp, Link2, LoaderCircle, Trash2 } from "lucide-react";
import { useId, useRef, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Field, FieldError, Input } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { countOf } from "@/lib/agent";
import type { EmployerSource, KnownEmployer } from "@/lib/api/client";
import { useAddSource, useRemoveSource } from "@/lib/api/employers";
import { messageOf } from "@/lib/api/errors";
import { MAX_FILE_BYTES } from "@/lib/documents";
import { EMPLOYER_FILES, whenSaid } from "@/lib/known-employers";

function Source({ source, notes, onDelete }: { source: EmployerSource; notes: number; onDelete: () => void }) {
  const Icon = source.kind === "file" ? FileText : Link2;
  return (
    <li className="flex items-start gap-3 py-3 first:pt-0">
      <Icon className="mt-0.5 size-4 shrink-0 text-fg-muted" aria-hidden="true" />
      <div className="min-w-0 flex-1 space-y-0.5 text-sm [overflow-wrap:anywhere]">
        {source.url ? (
          <a
            href={source.url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-fg underline decoration-field underline-offset-4 hover:text-accent-text hover:decoration-current"
          >
            {source.title}
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
        ) : (
          <p className="text-fg">{source.title}</p>
        )}
        <p className="text-xs text-fg-muted">
          {notes ? countOf(notes, "note") : "Nothing in it for an application"}, {whenSaid(source)}
        </p>
      </div>
      <Button size="icon" variant="ghost" aria-label={`Remove ${source.title}`} onClick={onDelete} className="-my-1.5 -mr-2">
        <Trash2 aria-hidden="true" />
      </Button>
    </li>
  );
}

/** Pages and files that somebody brings along. An agent takes notes from them, for nobody else. */
export function OwnSourcesCard({ known, inDemo }: { known: KnownEmployer; inDemo: boolean }) {
  const id = useId();
  const file = useRef<HTMLInputElement>(null);
  const add = useAddSource(known.key);
  const remove = useRemoveSource(known.key);
  const [address, setAddress] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<EmployerSource | null>(null);
  const mine = known.sources.filter((source) => source.mine);
  useOnLeave(() => {
    setDeleting(null);
    setProblem(null);
    add.reset();
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    setProblem(null);
    if (address.trim() && !add.isPending) add.mutate(address.trim(), { onSuccess: () => setAddress("") });
  }

  function take(chosen: File | undefined) {
    if (!chosen || add.isPending) return;
    add.reset();
    const over = chosen.size > MAX_FILE_BYTES;
    setProblem(over ? "This file is over 4 MB. Try a smaller one." : null);
    if (!over) add.mutate(chosen);
  }

  const reading = add.isPending ? add.variables : null;
  return (
    <Card aria-labelledby={`${id}-title`}>
      <CardHeader
        id={`${id}-title`}
        title="Your links and files"
        description="An article, their annual report, a talk by one of their engineers. An agent takes notes from it, for you alone."
      />
      {inDemo ? (
        <p className="text-sm leading-relaxed text-fg-muted">
          A model reads what you add, and the demo asks none. What you write above works here as well.
        </p>
      ) : (
        <div className="grid grid-cols-1 gap-4">
          {mine.length ? (
            <ul aria-label="What you added" className="divide-y divide-line">
              {mine.map((source) => (
                <Source
                  key={source.id}
                  source={source}
                  notes={known.notes.filter((note) => note.source_id === source.id).length}
                  onDelete={() => setDeleting(source)}
                />
              ))}
            </ul>
          ) : null}
          <form onSubmit={submit} className="space-y-3">
            <Field id={`${id}-link`} label="Add a link">
              <div className="flex gap-2">
                <Input
                  id={`${id}-link`}
                  type="text"
                  inputMode="url"
                  autoComplete="off"
                  spellCheck={false}
                  placeholder="https://"
                  value={address}
                  disabled={add.isPending}
                  onChange={(event) => setAddress(event.target.value)}
                />
                <Button type="submit" variant="secondary" disabled={add.isPending || !address.trim()}>
                  Add
                </Button>
              </div>
            </Field>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
              <Button size="sm" variant="secondary" disabled={add.isPending} onClick={() => file.current?.click()}>
                <FileUp aria-hidden="true" />
                Choose a file
              </Button>
              <span className="text-xs text-fg-muted">PDF, Word, a page or a text</span>
            </div>
          </form>
          <input
            ref={file}
            type="file"
            accept={EMPLOYER_FILES}
            className="sr-only"
            tabIndex={-1}
            aria-hidden="true"
            onChange={(event) => {
              take(event.target.files?.[0]);
              event.target.value = "";
            }}
          />
          <p role="status" className="flex items-center gap-2 text-sm text-fg-muted empty:sr-only">
            {reading ? (
              <>
                <LoaderCircle className="size-4 shrink-0 animate-spin" aria-hidden="true" />
                {typeof reading === "string" ? "Reading the page..." : "Reading the file..."}
              </>
            ) : null}
          </p>
          <FieldError>{problem}</FieldError>
          <Problem error={add.error} />
        </div>
      )}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => {
          if (open) return;
          setDeleting(null);
          remove.reset();
        }}
        title={`Remove \u201c${deleting?.title ?? ""}\u201d?`}
        description="The notes from it go, too. Letters that are there stay the way they are."
        confirm="Remove"
        pending={remove.isPending}
        error={messageOf(remove.error)}
        onConfirm={() => deleting && remove.mutate(deleting.id, { onSuccess: () => setDeleting(null) })}
      />
    </Card>
  );
}
