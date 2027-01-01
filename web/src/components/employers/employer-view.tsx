"use client";

import { ArrowUpRight, CircleAlert } from "lucide-react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { PeopleCard } from "@/components/outreach/people-card";
import { Chip } from "@/components/ui/chip";
import { Dotted } from "@/components/ui/dotted";
import { LoadError } from "@/components/ui/load-error";
import { Skeleton } from "@/components/ui/skeleton";
import type { KnownEmployer } from "@/lib/api/client";
import { useEmployer } from "@/lib/api/employers";
import { siteOf } from "@/lib/adding";
import { registerPhrase, troubleOf } from "@/lib/known-employers";

import { EmployerBackLink } from "./employer-link";
import { KnownCard } from "./known-card";
import { OwnSourcesCard } from "./own-sources-card";
import { OwnWordsCard } from "./own-words-card";
import { TheirJobs } from "./their-jobs";

const linkClasses = "underline decoration-field underline-offset-4 hover:text-accent-text hover:decoration-current";

function Header({ known }: { known: KnownEmployer }) {
  const { name, website, registered, made_up: madeUp } = known;
  const trouble = troubleOf(known);
  return (
    <header className="space-y-4">
      <div className="space-y-2">
        <h1 className="text-3xl font-bold tracking-tight text-fg [overflow-wrap:anywhere]">{name}</h1>
        <Dotted className="text-sm leading-6 text-fg-muted">
          {madeUp ? (
            website && siteOf(website)
          ) : website ? (
            <a href={website} target="_blank" rel="noopener noreferrer" className={linkClasses}>
              {siteOf(website)}
              <ArrowUpRight className="ml-0.5 inline size-3.5 align-baseline" aria-hidden="true" />
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
          ) : null}
          {registered ? (
            <a href={registered.url} target="_blank" rel="noopener noreferrer" className={linkClasses}>
              {registerPhrase(registered, name)}
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
          ) : null}
          {registered?.town}
          {registered?.does}
        </Dotted>
      </div>
      {madeUp ? <Chip>Made up for the demo</Chip> : null}
      {trouble ? (
        <p className="flex items-start gap-2 text-sm leading-relaxed text-warning">
          <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
          <span>{trouble} That doesn&apos;t have to change your mind, and it never goes into a letter.</span>
        </p>
      ) : null}
    </header>
  );
}

/** Everything about one employer: what's known, what someone adds, and the jobs there. */
export function EmployerView({ employerKey }: { employerKey: string }) {
  const { data: known, isPending, error, refetch } = useEmployer(employerKey);
  const inDemo = useInDemo();
  return (
    <article className="space-y-6">
      <EmployerBackLink />
      {isPending ? (
        <div className="space-y-4">
          <Skeleton className="h-9 w-1/2" />
          <Skeleton className="h-4 w-1/3" />
          <Skeleton className="h-96 rounded-xl" />
        </div>
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : (
        <div data-wide className="space-y-8">
          {/* React puts this in front of the page's own title, so tabs can be told apart. */}
          <title>{`${known.name} | Employers | Landswell`}</title>
          <Header known={known} />
          {/* On small screens what someone adds comes before the jobs. */}
          <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_22rem] xl:grid-rows-[auto_1fr]">
            <div className="min-w-0">
              <KnownCard known={known} inDemo={inDemo} />
            </div>
            <aside className="min-w-0 space-y-6 xl:col-start-2 xl:row-span-2 xl:row-start-1">
              <OwnWordsCard known={known} />
              <OwnSourcesCard known={known} inDemo={inDemo} />
              <PeopleCard employerKey={known.key} />
            </aside>
            <div className="min-w-0 pt-2">
              <TheirJobs employerKey={employerKey} name={known.name} />
            </div>
          </div>
        </div>
      )}
    </article>
  );
}
