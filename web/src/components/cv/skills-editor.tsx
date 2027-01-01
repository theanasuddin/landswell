"use client";

import { LoaderCircle } from "lucide-react";
import { useId, useState, type FormEvent, type KeyboardEvent } from "react";

import { useUnsavedWarning } from "@/components/forms/use-unsaved-warning";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useListSkills } from "@/lib/api/cvs";
import { skillsIn } from "@/lib/cv";

import { usePlace } from "./place";

/** The skills on one CV as a list to type in: in another order, with one less or one more. */
export function SkillsEditor({
  names,
  known,
  onDone,
}: {
  names: string[];
  /** What they're called on the profile, for a name with a comma in it. */
  known: string[];
  onDone: () => void;
}) {
  const { of, written } = usePlace();
  const hintId = useId();
  const list = useListSkills(of);
  const before = names.join(", ");
  const [draft, setDraft] = useState(before);
  useUnsavedWarning(draft !== before);

  function save() {
    if (list.isPending) return;
    const said = skillsIn(draft, [...known, ...names]);
    if (said.join(", ") === before) return onDone();
    list.mutate(said, { onSuccess: onDone });
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "Escape") {
      event.preventDefault();
      onDone();
    }
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      save();
    }
  }

  return (
    <form
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        save();
      }}
      className="my-2 space-y-2"
    >
      <Textarea
        aria-label="Skills"
        aria-describedby={hintId}
        lang={written}
        autoFocus
        rows={3}
        value={draft}
        maxLength={6_000}
        onChange={(event) => setDraft(event.target.value)}
        onKeyDown={onKeyDown}
        className="min-h-0! field-sizing-content text-[0.9375rem]!"
      />
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" size="sm" variant="secondary" disabled={list.isPending}>
          {list.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          Save
        </Button>
        <Button size="sm" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
        <p id={hintId} className="text-xs text-fg-muted">
          With commas between them. The first ones get read.
        </p>
      </div>
      <Problem error={list.error} />
    </form>
  );
}
