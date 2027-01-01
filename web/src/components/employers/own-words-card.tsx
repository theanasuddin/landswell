"use client";

import { useId, useState, type FormEvent } from "react";

import { useSavedFlash } from "@/components/forms/use-saved-flash";
import { useUnsavedWarning } from "@/components/forms/use-unsaved-warning";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Textarea } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import type { KnownEmployer } from "@/lib/api/client";
import { useSaveOwnWords } from "@/lib/api/employers";

const LONGEST = 4_000;

/** What someone knows that's on no page: a talk with a recruiter, or why they like the product. */
export function OwnWordsCard({ known: { key, own_words: stored } }: { known: KnownEmployer }) {
  const id = useId();
  const save = useSaveOwnWords(key);
  const [saved, flash] = useSavedFlash();
  const [text, setText] = useState(stored);
  const [there, setThere] = useState(stored);
  // Another tab has changed it, and here nobody has.
  if (stored !== there) {
    setThere(stored);
    if (text === there) setText(stored);
  }
  const dirty = text.trim() !== stored.trim();
  useUnsavedWarning(dirty);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (dirty && !save.isPending) save.mutate(text.trim(), { onSuccess: flash });
  }

  return (
    <Card aria-labelledby={`${id}-title`}>
      <form onSubmit={submit}>
        <CardHeader
          id={`${id}-title`}
          title="What you know about them"
          description="A talk with their recruiter, whom you met at a fair, what you think of their product. Only you see it."
        />
        <div className="space-y-3">
          <Textarea
            id={id}
            aria-labelledby={`${id}-title`}
            aria-describedby={`${id}-hint`}
            value={text}
            maxLength={LONGEST}
            placeholder="Their recruiter said that the team doubles this year and that everyone takes turns with support."
            onChange={(event) => setText(event.target.value)}
            className="max-h-96 min-h-28! field-sizing-content"
          />
          <p id={`${id}-hint`} className="text-xs leading-relaxed text-fg-muted">
            Letters can use it. Sentences about pay, permits and your first day stay with us.
          </p>
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" size="sm" variant={dirty ? "primary" : "secondary"} disabled={!dirty || save.isPending}>
              {save.isPending ? "Saving..." : "Save"}
            </Button>
            {dirty && stored ? (
              <Button size="sm" variant="ghost" disabled={save.isPending} onClick={() => setText(stored)}>
                Discard
              </Button>
            ) : null}
            <p role="status" className="text-sm text-success">
              {saved && !dirty ? "Saved" : null}
            </p>
          </div>
          <Problem error={save.error} />
        </div>
      </form>
    </Card>
  );
}
