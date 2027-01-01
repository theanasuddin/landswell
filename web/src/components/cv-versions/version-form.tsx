"use client";

import { LoaderCircle } from "lucide-react";
import { useState, type FormEvent, type RefObject } from "react";

import { Button } from "@/components/ui/button";
import { MultiChoiceChips } from "@/components/ui/choice-chips";
import { describedBy, Field, Input } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import type { CvVersionInput, CvVersions } from "@/lib/api/client";
import { FIRST_KINDS, LONGEST_NAME } from "@/lib/cv-versions";

/** What a version is called, and which jobs it's for. */
export function VersionForm({
  known,
  start,
  save,
  pending,
  error,
  first,
  onSave,
}: {
  known: CvVersions;
  start: Required<CvVersionInput>;
  /** What the button says. */
  save: string;
  pending: boolean;
  error: unknown;
  /** Where the cursor starts. */
  first?: RefObject<HTMLInputElement | null>;
  onSave: (said: CvVersionInput) => void;
}) {
  const [name, setName] = useState(start.name);
  const [roles, setRoles] = useState(start.roles);
  const [every, setEvery] = useState(false);
  const [tried, setTried] = useState(false);
  const missing = tried && !name.trim() ? "Give it a name" : undefined;
  const hint = "Only you see it. The file keeps its usual name.";
  // Those that are picked already, whether they're among the first or not.
  const offered = known.work.filter(
    ({ value }, index) => every || index < FIRST_KINDS || start.roles.includes(value) || roles.includes(value),
  );

  function submit(event: FormEvent) {
    event.preventDefault();
    setTried(true);
    if (name.trim() && !pending) onSave({ name: name.trim(), roles });
  }

  return (
    <form onSubmit={submit} noValidate className="grid grid-cols-1 gap-6">
      <Field id="version-name" label="Name" hint={hint} error={missing}>
        <Input
          ref={first}
          id="version-name"
          value={name}
          maxLength={LONGEST_NAME}
          placeholder="Data jobs"
          autoComplete="off"
          onChange={(event) => setName(event.target.value)}
          {...describedBy("version-name", { hint, error: missing })}
        />
      </Field>
      <div className="space-y-3">
        <MultiChoiceChips
          name="version-roles"
          legend="Which jobs is it for?"
          options={offered}
          value={roles}
          onChange={setRoles}
        />
        {offered.length < known.work.length ? (
          <Button size="sm" variant="ghost" onClick={() => setEvery(true)} className="-ml-3">
            More kinds of work
          </Button>
        ) : null}
        <p className="text-sm leading-relaxed text-fg-muted">
          When you save a job, its CV starts from the version for that kind of work. With none chosen here, this one is
          used only where you pick it.
        </p>
      </div>
      <Problem error={error} />
      <div>
        <Button type="submit" disabled={pending}>
          {pending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          {save}
        </Button>
      </div>
    </form>
  );
}
