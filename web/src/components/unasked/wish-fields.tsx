"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { SingleChoiceChips } from "@/components/ui/choice-chips";
import { describedBy, Field, FieldError, Input } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import { useKindsOfWork } from "@/lib/api/unasked";
import { FIRST_KINDS, labelOf, type Wish } from "@/lib/unasked";

/** What someone would like to do there, and where. */
export function WishFields({
  id,
  wish,
  missing,
  onChange,
}: {
  id: string;
  wish: Wish;
  /** They pressed the button without picking a kind of work. */
  missing: boolean;
  onChange: (wish: Wish) => void;
}) {
  const { data, error } = useKindsOfWork();
  const [every, setEvery] = useState(false);
  const kinds = data?.kinds ?? [];
  const offered = kinds.filter(({ value }, index) => every || index < FIRST_KINDS || value === wish.role);
  const hint = "Only if that says too little, such as “Data engineer or analyst”. It stands on top of the letter.";
  return (
    <>
      <div className="space-y-3">
        {data ? (
          <SingleChoiceChips
            name={`${id}-role`}
            legend="What would you like to do there?"
            options={offered}
            value={wish.role}
            onChange={(role) => onChange({ ...wish, role })}
          />
        ) : error ? (
          <FieldError>The kinds of work didn&apos;t load. Reload the page to try again.</FieldError>
        ) : (
          <Skeleton className="h-24 rounded-lg" />
        )}
        {data && offered.length < kinds.length ? (
          <Button size="sm" variant="ghost" onClick={() => setEvery(true)} className="-ml-3">
            More kinds of work
          </Button>
        ) : null}
        {missing ? <FieldError>Pick one kind of work.</FieldError> : null}
      </div>
      <div className="grid grid-cols-1 items-start gap-6 sm:grid-cols-2">
        <Field id={`${id}-title`} label="Title" optional hint={hint}>
          <Input
            id={`${id}-title`}
            value={wish.title}
            maxLength={120}
            autoComplete="off"
            placeholder={(wish.role && labelOf(wish.role, kinds)) || "Data engineer or analyst"}
            onChange={(event) => onChange({ ...wish, title: event.target.value })}
            {...describedBy(`${id}-title`, { hint })}
          />
        </Field>
        <Field id={`${id}-place`} label="Place" optional>
          <Input
            id={`${id}-place`}
            value={wish.location}
            maxLength={120}
            autoComplete="off"
            placeholder="Tampere or remote"
            onChange={(event) => onChange({ ...wish, location: event.target.value })}
          />
        </Field>
      </div>
    </>
  );
}
