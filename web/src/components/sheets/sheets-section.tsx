"use client";

import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { useSheets } from "@/lib/api/sheets";

import { NewSheetButton } from "./new-sheet";
import { SheetRow } from "./sheet-row";

/** What they've made here besides CVs and letters. */
export function SheetsSection() {
  const { data, error } = useSheets();
  return (
    <section id="sheets" aria-labelledby="sheets-title" className="scroll-mt-24 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <h2 id="sheets-title" className="text-lg font-semibold text-fg">
          References, projects and other texts
        </h2>
        {data ? <NewSheetButton /> : null}
      </div>
      {data?.items.length ? (
        <ul className="space-y-3">
          {data.items.map((sheet) => (
            <SheetRow key={sheet.id} sheet={sheet} />
          ))}
        </ul>
      ) : data ? (
        <p className="max-w-prose text-sm leading-relaxed text-fg-muted">
          Some employers ask for more than a CV and a letter: people who can speak for you, a look at your best
          projects, a research plan. You can make them here, in the design of your CV.
        </p>
      ) : error ? (
        <Problem error={error} />
      ) : (
        <Skeleton className="h-20 rounded-xl" />
      )}
    </section>
  );
}
