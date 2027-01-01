"use client";

import Link from "next/link";
import { useId } from "react";

import { JobCard } from "@/components/jobs/job-card";
import { Button } from "@/components/ui/button";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { useEmployerJobs } from "@/lib/api/employers";
import { openApplicationHref } from "@/lib/unasked";

/** What someone has applied for there or wants to, and what else is open. */
export function TheirJobs({ employerKey, name: employer }: { employerKey: string; name: string }) {
  const id = useId();
  const { data, error, refetch } = useEmployerJobs(employerKey);
  if (!data) {
    if (!error) return <Skeleton className="h-40 rounded-xl" />;
    return (
      <div className="space-y-3">
        <Problem error={error} />
        <Button variant="secondary" size="sm" onClick={() => void refetch()}>
          Try again
        </Button>
      </div>
    );
  }
  const yours = data.items.filter((job) => job.application);
  const others = data.items.filter((job) => !job.application);
  return (
    <div className="space-y-8">
      {[
        { name: "Your applications there", jobs: yours },
        { name: yours.length ? "What else is open" : "Open jobs", jobs: others },
      ].map(({ name, jobs }, index) =>
        jobs.length ? (
          <section key={name} aria-labelledby={`${id}-${index}`} className="space-y-3">
            <h2 id={`${id}-${index}`} className="text-lg font-semibold leading-tight text-fg">
              {name}
            </h2>
            <ul className="grid grid-cols-1 gap-3">
              {jobs.map((job) => (
                <JobCard
                  key={job.id}
                  job={job}
                  href={job.application ? `/applications/${job.application.id}` : undefined}
                  showTurnedDown
                />
              ))}
            </ul>
          </section>
        ) : null,
      )}
      <p className="text-sm leading-relaxed text-fg-muted">
        {others.length ? "Nothing that fits? " : "They have no other open jobs here at the moment. "}
        <Link
          href={openApplicationHref(employer)}
          className="font-medium text-accent-text underline-offset-4 hover:underline"
        >
          Write an open application
        </Link>
      </p>
    </div>
  );
}
