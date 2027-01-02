"use client";

import { Check, Minus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Card, CardHeader } from "@/components/ui/card";
import { Segmented } from "@/components/ui/segmented";
import type { Trends } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { jobsCount, monthName, paySentence, sourcesLabel } from "@/lib/insights";
import { filtersToSearch, NO_FILTERS } from "@/lib/jobs";

import { Legend } from "./bar-row";

type Trend = Trends["kinds"][number];
type Month = Trend["months"][number];

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";

/** One column for each month, with the jobs in Finland at the bottom. */
function Columns({ months }: { months: Month[] }) {
  const most = Math.max(...months.map(({ finland, elsewhere }) => finland + elsewhere), 1);
  const part = "min-h-0.5 w-full last:rounded-t-none first:rounded-t";
  return (
    <ol className="grid auto-cols-[minmax(0,5rem)] grid-flow-col border-b border-line">
      {months.map(({ month, finland, elsewhere, complete }) => {
        const total = finland + elsewhere;
        const says = `${jobsCount(total)}, ${finland.toLocaleString("en")} in Finland and ${elsewhere.toLocaleString("en")} elsewhere`;
        const when = `${monthName(month, "with year")}${complete ? "" : " so far"}`;
        return (
          <li key={month} title={`${when}: ${says}`} className="relative flex flex-col items-center">
            <span className="sr-only">
              {when}: {says}
            </span>
            <span className="flex h-36 w-6 flex-col items-center justify-end" aria-hidden="true">
              <span className="pb-1 text-xs tabular-nums text-fg">{total.toLocaleString("en")}</span>
              <span className="flex w-full flex-col gap-0.5" style={{ height: `${(total / most) * 80}%` }}>
                {elsewhere ? <span className={cn(part, "bg-fg/45")} style={{ flexGrow: elsewhere }} /> : null}
                {finland ? <span className={cn(part, "bg-fg/90")} style={{ flexGrow: finland }} /> : null}
              </span>
            </span>
            <span className="absolute top-full pt-1.5 text-center text-xs leading-tight text-fg-muted" aria-hidden="true">
              {monthName(month, "short")}
              {complete ? null : <span className="block">so far</span>}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

function Moved({ title, skills, up }: { title: string; skills: Trend["more"]; up: boolean }) {
  return (
    <div>
      <h3 className="text-sm font-medium text-fg">{title}</h3>
      <ul className="mt-2 space-y-1.5 text-sm">
        {skills.map(({ skill, known, now, before }) => {
          const Icon = known ? Check : Minus;
          return (
            <li key={skill} className="relative flex items-baseline justify-between gap-4">
              <span className="flex min-w-0 items-center gap-2 text-fg">
                <Icon className={cn("size-3.5 shrink-0", known ? "text-success" : "text-fg-muted")} aria-hidden="true" />
                <span className="min-w-0 wrap-break-word">{skill}</span>
                <span className="sr-only">{known ? " (on your profile)" : " (not on your profile)"}</span>
              </span>
              <span className="shrink-0 tabular-nums text-fg-muted">
                <span className="text-fg">{now}%</span> {up ? "up" : "down"} from {before}%
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function Skills({ trend }: { trend: Trend }) {
  if (!trend.compared) {
    return (
      <p>
        Once two months have enough ads to compare, this shows which skills they ask for more often, and
        which less.
      </p>
    );
  }
  const before = monthName(trend.compared.before);
  const now = monthName(trend.compared.now);
  if (!trend.more.length && !trend.less.length) {
    return (
      <p>
        The ads of {now} ask for about the same skills as those of {before}.
      </p>
    );
  }
  return (
    <div className="space-y-5">
      {trend.more.length ? <Moved title={`Asked for more often in ${now}`} skills={trend.more} up /> : null}
      {trend.less.length ? <Moved title={`Asked for less often in ${now}`} skills={trend.less} up={false} /> : null}
      <p className="text-xs">
        How many of a hundred ads name it as a must, next to {before}. Changes that could be chance are left out.
      </p>
    </div>
  );
}

/** How many jobs come up each month in the work they want, and what the ads ask for. */
export function TrendsCard({ trends }: { trends: Trends }) {
  const [picked, setPicked] = useState<Trend["kind"] | null>(null);
  const trend = trends.kinds.find(({ kind }) => kind === picked) ?? trends.kinds[0];
  const pay = paySentence(trends.pay);
  return (
    <Card aria-labelledby="trends-title" className="xl:col-span-2">
      <CardHeader
        id="trends-title"
        title="Month by month"
        description={`New jobs in ${trend.label}, at the ${sourcesLabel(trends)} we've read all that time.`}
      />
      {trends.kinds.length > 1 ? (
        <div className="mb-5">
          <Segmented
            name="trend-kind"
            label="Kind of work"
            options={trends.kinds.map(({ kind, label }) => ({ value: kind, label }))}
            value={trend.kind}
            onChange={setPicked}
          />
        </div>
      ) : null}
      <div className="grid grid-cols-1 gap-x-12 gap-y-8 xl:grid-cols-2">
        <div>
          <Legend
            items={[
              { fill: "bg-fg/90", label: "In Finland" },
              { fill: "bg-fg/45", label: "Elsewhere" },
            ]}
          />
          <div className="pb-10 pt-3">
            <Columns months={trend.months} />
          </div>
          <p className="text-sm">
            <Link href={`/jobs${filtersToSearch({ ...NO_FILTERS, kind: [trend.kind] })}`} className={linkClasses}>
              See the ones that are open
            </Link>
          </p>
        </div>
        <div className="space-y-5 text-sm leading-relaxed text-fg-muted">
          <Skills trend={trend} />
          {pay ? (
            <p className="border-t border-line pt-4">
              {pay}{" "}
              <Link
                href={`/jobs${filtersToSearch({ ...NO_FILTERS, country: ["FI"], names_pay: true })}`}
                className={linkClasses}
              >
                See them
              </Link>
            </p>
          ) : null}
        </div>
      </div>
    </Card>
  );
}
