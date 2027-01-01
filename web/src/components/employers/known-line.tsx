"use client";

import { useWithoutAnAd } from "@/components/unasked/without-an-ad";
import type { ApplicationDetail } from "@/lib/api/client";
import { countOf } from "@/lib/agent";
import { useEmployer } from "@/lib/api/employers";
import { usableNotes } from "@/lib/known-employers";

import { EmployerLink } from "./employer-link";

/** Before a letter gets written: what it can say about the employer that isn't in the ad. */
export function KnownLine({ company: { key, name } }: { company: ApplicationDetail["job"]["company"] }) {
  const { data: known } = useEmployer(key);
  const withoutAnAd = useWithoutAnAd();
  if (!known) return null;
  const notes = usableNotes(known).length;
  const there = [notes ? countOf(notes, "note") : null, known.own_words ? "what you wrote" : null].filter(Boolean);
  return (
    <p className="text-sm leading-relaxed text-fg-muted">
      {known.being_read
        ? `An agent is reading up on ${name} right now. Wait a minute, and the draft can use what it finds. `
        : there.length
          ? `${withoutAnAd ? "The" : "Apart from the ad, the"} draft can use ${there.join(" and ")} about ${name}. `
          : withoutAnAd
            ? `The draft knows nothing about ${name} yet, and without an ad that's what it needs most. `
            : `All the draft knows about ${name} is the ad. `}
      <EmployerLink employerKey={key} className="font-medium text-accent-text underline-offset-4 hover:underline">
        {known.being_read || there.length ? "See what's known" : "Find out more about them"}
      </EmployerLink>
    </p>
  );
}
