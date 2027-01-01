"use client";

import { ArrowUpRight, Undo2, X } from "lucide-react";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { Dotted } from "@/components/ui/dotted";
import { Problem } from "@/components/ui/problem";
import type { EmployerNote, EmployerSource, KnownEmployer } from "@/lib/api/client";
import { useStrikeNote } from "@/lib/api/employers";
import { notesByTopic, notesOf, whenSaid } from "@/lib/known-employers";

const linkClasses = "leading-6 underline decoration-field underline-offset-4 hover:text-accent-text hover:decoration-current";

/** Where something is from. What's made up for the demo leads nowhere. */
export function SourceName({ source, madeUp }: { source: EmployerSource; madeUp: boolean }) {
  const name = source.place ?? source.title;
  if (!source.url || madeUp) return <>{name}</>;
  return (
    <a href={source.url} target="_blank" rel="noopener noreferrer" className={linkClasses}>
      {name}
      <ArrowUpRight className="ml-0.5 inline size-3 align-baseline" aria-hidden="true" />
      <span className="sr-only"> (opens in a new tab)</span>
    </a>
  );
}

function Note({
  note,
  source,
  madeUp,
  busy,
  onStrike,
}: {
  note: EmployerNote;
  source: EmployerSource | undefined;
  madeUp: boolean;
  busy: boolean;
  onStrike: (struck: boolean) => void;
}) {
  const quoteId = useId();
  const [open, setOpen] = useState(false);
  return (
    <li className="flex items-start gap-3">
      <div className="min-w-0 flex-1 space-y-1 [overflow-wrap:anywhere]">
        {note.struck ? (
          <p className="text-sm leading-relaxed text-fg-muted">
            <span className="sr-only">Crossed out: </span>
            <s>{note.says}</s>
          </p>
        ) : (
          <p className="text-sm leading-relaxed text-fg">{note.says}</p>
        )}
        <Dotted className="-my-1 text-xs leading-6 text-fg-muted">
          {source ? <SourceName source={source} madeUp={madeUp} /> : null}
          {source ? whenSaid(source) : null}
          {source?.mine ? "only you see it" : null}
          {note.quote ? (
            <button type="button" aria-expanded={open} aria-controls={quoteId} onClick={() => setOpen(!open)} className={linkClasses}>
              {open ? "Hide their words" : "Their words"}
            </button>
          ) : null}
        </Dotted>
        {note.quote && open ? (
          <blockquote id={quoteId} className="border-l border-line pl-3 text-xs leading-relaxed text-fg-muted">
            &ldquo;{note.quote}&rdquo;
          </blockquote>
        ) : null}
      </div>
      <Button
        size="icon"
        variant="ghost"
        disabled={busy}
        aria-label={note.struck ? `Bring back: ${note.says}` : `Cross out: ${note.says}`}
        title={note.struck ? "Bring it back" : "Cross it out"}
        onClick={() => onStrike(!note.struck)}
        className="-my-1.5 -mr-2"
      >
        {note.struck ? <Undo2 aria-hidden="true" /> : <X aria-hidden="true" />}
      </Button>
    </li>
  );
}

/** Everything that's known, by what it's about. */
export function Notes({ known }: { known: KnownEmployer }) {
  const strike = useStrikeNote(known.key);
  const sources = new Map(known.sources.map((source) => [source.id, source]));
  return (
    <div className="space-y-6">
      {notesByTopic(notesOf(known)).map(({ about, name, notes }) => (
        <section key={about} className="space-y-3">
          <h3 className="text-sm font-medium text-fg-muted">{name}</h3>
          <ul className="space-y-4">
            {notes.map((note) => (
              <Note
                key={note.id}
                note={note}
                source={sources.get(note.source_id)}
                madeUp={known.made_up}
                busy={strike.isPending && strike.variables.id === note.id}
                onStrike={(struck) => strike.mutate({ id: note.id, struck })}
              />
            ))}
          </ul>
        </section>
      ))}
      <Problem error={strike.error} />
    </div>
  );
}
