import type { ReactNode } from "react";

import { ButtonLink } from "@/components/ui/button";
import type { AskedFor, AskedForInFinland } from "@/lib/api/numbers";
import { countedAt, finnishSentence, payRange, share, whereFrom } from "@/lib/asked-for";

/** One line of a chart: a name, a bar and the share of the jobs. */
function ShareRow({ name, jobs, of, most }: { name: string; jobs: number; of: number; most: number }) {
  return (
    <li className="grid grid-cols-2 items-center gap-3 py-1.5 sm:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <span className="min-w-0 text-sm leading-snug wrap-break-word">{name}</span>
      <span className="flex items-center gap-2">
        {jobs ? (
          <span
            className="h-2.5 min-w-0.5 rounded-r bg-fg/90"
            style={{ width: `calc((100% - 4rem) * ${jobs / of / Math.max(most, 0.01)})` }}
            aria-hidden="true"
          />
        ) : null}
        <span className="text-xs tabular-nums text-fg-muted">{share(jobs, of)}</span>
      </span>
    </li>
  );
}

function Skills({ asked, most }: { asked: AskedFor; most: number }) {
  return (
    <ol aria-label="Skills, the most wanted first">
      {asked.skills.map(({ slug, name, jobs }) => (
        <ShareRow key={slug} name={name} jobs={jobs} of={asked.jobs} most={most} />
      ))}
    </ol>
  );
}

function Fact({ value, children }: { value: string; children: ReactNode }) {
  return (
    <li className="space-y-1 bg-fill px-5 py-4 md:px-6 md:py-5">
      <p className="text-2xl font-semibold tracking-tight tabular-nums">{value}</p>
      <p className="text-sm leading-relaxed text-fg-muted">{children}</p>
    </li>
  );
}

function Kind({ asked, most }: { asked: AskedFor; most: number }) {
  return (
    <section aria-labelledby={asked.key} className="grid grid-cols-1 gap-6 border-t border-line py-10 md:grid-cols-[1fr_1.6fr] md:gap-12">
      <div className="space-y-4">
        <div className="space-y-1">
          <h2 id={asked.key} className="scroll-mt-8 text-2xl font-bold tracking-tight">
            {asked.name}
          </h2>
          <p className="text-sm text-fg-muted">{whereFrom(asked)}</p>
        </div>
        <dl className="space-y-3 text-sm">
          <div>
            <dt className="text-fg-muted">Finnish</dt>
            <dd>{finnishSentence(asked)}</dd>
          </div>
          {asked.years ? (
            <div>
              <dt className="text-fg-muted">Experience</dt>
              <dd>
                {asked.years} years in the middle, in the {asked.with_years} ads that say
              </dd>
            </div>
          ) : null}
          {asked.pay ? (
            <div>
              <dt className="text-fg-muted">Pay before tax</dt>
              <dd>
                {payRange(asked.pay)} a month in the middle, in the {asked.pay.jobs} ads that say
              </dd>
            </div>
          ) : null}
        </dl>
      </div>
      <Skills asked={asked} most={most} />
    </section>
  );
}

/** What the open jobs ask for: first all of them, then one kind of work after another. */
export function AskedForNow({ found: { all, kinds, counted_at } }: { found: AskedForInFinland }) {
  const { finnish, years, with_years, pay } = all;
  // One scale for all charts, so that one can be held against the other.
  const most = Math.max(...[all, ...kinds].flatMap(({ skills, jobs }) => skills.map((skill) => skill.jobs / jobs)), 0.01);
  return (
    <>
      <div className="space-y-3 pb-12">
        <ul className="grid gap-px overflow-hidden rounded-xl bg-line ring-1 ring-line sm:grid-cols-3" aria-label="In short">
          <Fact value={share(finnish.not_asked, all.jobs)}>
            don&apos;t ask for Finnish. {share(finnish.needed, all.jobs)} need it, and for{" "}
            {share(finnish.plus, all.jobs)} it&apos;s a plus.
          </Fact>
          {pay ? (
            <Fact value={payRange(pay)}>a month before tax, in the middle of the {pay.jobs} ads that name the pay.</Fact>
          ) : null}
          {years ? (
            <Fact value={`${years} years`}>of experience, in the middle of the {with_years} ads that name any.</Fact>
          ) : null}
        </ul>
        <p className="text-sm text-fg-muted">
          {whereFrom(all)}, counted on <time dateTime={counted_at}>{countedAt(counted_at)}</time>, Finnish time.
        </p>
      </div>

      <section aria-labelledby="all" className="grid grid-cols-1 gap-6 border-t border-line py-10 md:grid-cols-[1fr_1.6fr] md:gap-12">
        <div className="space-y-4">
          <h2 id="all" className="scroll-mt-8 text-2xl font-bold tracking-tight">
            Most wanted in all of them
          </h2>
          <p className="max-w-prose text-sm leading-relaxed text-fg-muted">
            The share of ads that ask for each skill. What an ad only mentions doesn&apos;t count.
          </p>
          {kinds.length ? (
            <nav aria-label="Kinds of work">
              <ul className="flex flex-wrap gap-2">
                {kinds.map(({ key, name }) => (
                  <li key={key}>
                    <ButtonLink href={`#${key}`} variant="secondary" size="sm">
                      {name}
                    </ButtonLink>
                  </li>
                ))}
              </ul>
            </nav>
          ) : null}
        </div>
        <Skills asked={all} most={most} />
      </section>

      {kinds.map((kind) => (
        <Kind key={kind.key} asked={kind} most={most} />
      ))}
    </>
  );
}
