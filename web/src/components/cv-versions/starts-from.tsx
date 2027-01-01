"use client";

import Link from "next/link";
import { useId } from "react";

import { Card } from "@/components/ui/card";
import { SingleChoiceChips } from "@/components/ui/choice-chips";
import { Problem } from "@/components/ui/problem";
import type { CvForJob } from "@/lib/api/client";
import { useBeginFrom } from "@/lib/api/cvs";
import { fittingOf, startOf, versionHref } from "@/lib/cv-versions";

/** Which of their CVs this one starts from. There's nothing to pick until they keep a version. */
export function StartsFrom({ applicationId, cv }: { applicationId: string; cv: CvForJob }) {
  const noteId = useId();
  const begin = useBeginFrom(applicationId);
  const { start, status } = cv;
  if (!start.versions.length) return null;
  const now = startOf(start);
  const fitting = fittingOf(start);
  return (
    <Card aria-label="What this CV starts from" aria-describedby={noteId}>
      <fieldset disabled={status === "writing" || begin.isPending} className="space-y-3 disabled:opacity-60">
        <SingleChoiceChips
          name="cv-start"
          legend="Starts from"
          noneLabel="Your profile"
          options={start.versions.map(({ id, name }) => ({ value: id, label: name }))}
          value={begin.isPending ? begin.variables : start.version}
          onChange={(version) => begin.mutate(version)}
        />
        <p id={noteId} className="text-sm leading-relaxed text-fg-muted">
          {now ? (
            <>
              {now.id === fitting?.id ? "That's your version for this kind of job. " : null}
              <Link
                href={versionHref(now.id)}
                className="font-medium text-accent-text underline-offset-4 hover:underline"
              >
                Open {now.name}
              </Link>{" "}
              to change it for every job that starts from it.
            </>
          ) : fitting ? (
            `${fitting.name} is your version for this kind of job.`
          ) : (
            "None of your versions is for this kind of job."
          )}
        </p>
      </fieldset>
      <Problem error={begin.error} />
    </Card>
  );
}
