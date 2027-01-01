"use client";

import { ArrowRight, CircleAlert } from "lucide-react";
import { useId } from "react";

import { Card, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useWithoutAnAd } from "@/components/unasked/without-an-ad";
import type { ApplicationDetail } from "@/lib/api/client";
import { useEmployer } from "@/lib/api/employers";
import { bestNotes, troubleOf } from "@/lib/known-employers";

import { EmployerLink } from "./employer-link";

const MOST = 3;

/** Beside an application: the gist of what's known about the employer, and the way to the rest. */
export function EmployerCard({ company: { key, name } }: { company: ApplicationDetail["job"]["company"] }) {
  const titleId = useId();
  const withoutAnAd = useWithoutAnAd();
  const { data: known, error } = useEmployer(key);
  if (error) return null;
  if (!known) return <Skeleton className="h-44 rounded-xl" />;
  const notes = bestNotes(known, MOST);
  const trouble = troubleOf(known);
  const there = notes.length > 0 || Boolean(known.own_words);
  return (
    <Card aria-labelledby={titleId}>
      <CardHeader id={titleId} title={`About ${name}`} />
      <div className="space-y-4 text-sm leading-relaxed">
        {trouble ? (
          <p className="flex items-start gap-2 text-warning">
            <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            {trouble}
          </p>
        ) : null}
        {notes.length ? (
          <ul className="space-y-3 text-fg [overflow-wrap:anywhere]">
            {notes.map(({ id, says }) => (
              <li key={id}>{says}</li>
            ))}
          </ul>
        ) : (
          <p className="text-fg-muted">
            {known.being_read
              ? "An agent is reading up on them right now."
              : known.own_words
                ? "You wrote down what you know about them."
                : `Nothing is known about them yet${withoutAnAd ? "" : ", apart from the ad"}. Letters get better when there is.`}
          </p>
        )}
        <EmployerLink
          employerKey={key}
          className="group inline-flex items-center gap-1 font-medium text-accent-text underline-offset-4 hover:underline"
        >
          {there ? "See it all, or add what you know" : "Find out more, or add what you know"}
          <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
        </EmployerLink>
      </div>
    </Card>
  );
}
