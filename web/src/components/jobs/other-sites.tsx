"use client";

import { ArrowUpRight } from "lucide-react";
import Link from "next/link";
import { useId, useState } from "react";

import { Field, Input } from "@/components/ui/field";
import { addJobHref } from "@/lib/adding";
import { useMe } from "@/lib/api/queries";
import { firstTown, OTHER_SITES } from "@/lib/other-sites";

/** What a field says: what someone typed, until the search beside it changes. */
function useFilledIn(usual: string) {
  const [typed, setTyped] = useState<{ over: string; value: string } | null>(null);
  const value = typed?.over === usual ? typed.value : usual;
  return [value, (next: string) => setTyped({ over: usual, value: next })] as const;
}

/** The same search on the sites that Landswell doesn't read, each a press away. */
export function OtherSites({ words, onAddPage = false }: { words?: string; onAddPage?: boolean }) {
  const id = useId();
  const preferences = useMe().data?.preferences;
  const [what, setWhat] = useFilledIn(words?.trim() || preferences?.job_titles[0] || "");
  const [where, setWhere] = useFilledIn(firstTown(preferences?.locations ?? []));

  return (
    <section id="other-sites" aria-labelledby={id} className="scroll-mt-24 space-y-5">
      <div className="space-y-1.5">
        <h2 id={id} tabIndex={-1} className="text-lg font-semibold text-fg focus:outline-none">
          Search other job sites
        </h2>
        <p className="max-w-prose text-sm leading-relaxed text-fg-muted">
          Landswell doesn&apos;t read these. Each opens in a new tab, most with your search filled in.{" "}
          {onAddPage ? (
            "When you find a job there, bring its ad back here."
          ) : (
            <>
              When you find a job there,{" "}
              <Link href={addJobHref()} className="font-medium text-accent-text underline-offset-4 hover:underline">
                bring its ad here
              </Link>{" "}
              and it gets a score like the others.
            </>
          )}
        </p>
      </div>
      <div className="grid max-w-xl grid-cols-1 gap-4 sm:grid-cols-2">
        <Field id={`${id}-what`} label="Words">
          <Input
            id={`${id}-what`}
            value={what}
            maxLength={100}
            autoComplete="off"
            placeholder="Data engineer"
            onChange={(event) => setWhat(event.target.value)}
          />
        </Field>
        <Field id={`${id}-where`} label="Town">
          <Input
            id={`${id}-where`}
            value={where}
            maxLength={60}
            autoComplete="off"
            placeholder="All of Finland"
            onChange={(event) => setWhere(event.target.value)}
          />
        </Field>
      </div>
      <ul className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-4">
        {OTHER_SITES.map((site) => (
          <li key={site.name}>
            <a
              href={site.href(what.trim(), where.trim())}
              target="_blank"
              rel="noopener noreferrer"
              className="group relative flex h-full items-start justify-between gap-2 rounded-lg bg-surface/50 px-3.5 py-3 ring-1 ring-line transition-colors hover:bg-surface hover:ring-field"
            >
              <span className="min-w-0 space-y-0.5">
                <span className="block text-sm font-medium text-fg">{site.name}</span>
                <span className="block text-xs leading-relaxed text-fg-muted">{site.about}</span>
                <span className="sr-only">(opens in a new tab)</span>
              </span>
              <ArrowUpRight
                className="mt-0.5 size-4 shrink-0 text-fg-muted transition-colors group-hover:text-accent-text"
                aria-hidden="true"
              />
            </a>
          </li>
        ))}
      </ul>
    </section>
  );
}
