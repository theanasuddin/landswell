"use client";

import { ArrowLeft, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { LoadError } from "@/components/ui/load-error";
import { Skeleton } from "@/components/ui/skeleton";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { SheetPage } from "@/lib/api/client";
import { useSheet } from "@/lib/api/sheets";
import { SHEET_KINDS } from "@/lib/sheets";

import { ProjectsForm } from "./projects-form";
import { ReferencesForm } from "./references-form";
import { DeleteSheet } from "./sheet-actions";
import { StatementForm } from "./statement-form";

/** What it is, and for whom. */
function WhatItIs({ sheet: { kind, made_for: madeFor } }: { sheet: SheetPage }) {
  const what = kind === "statement" ? "A text of your own" : SHEET_KINDS.find(({ value }) => value === kind)?.label;
  if (!madeFor) return <>{what}, for any employer that asks for it</>;
  return (
    <>
      {what}, for{" "}
      {madeFor.application ? (
        <Link
          href={`/applications/${madeFor.application}`}
          className="font-medium text-accent-text underline-offset-4 hover:underline"
        >
          {madeFor.job} at {madeFor.company}
        </Link>
      ) : (
        madeFor.company
      )}
    </>
  );
}

function FormOf({ sheet }: { sheet: SheetPage }) {
  const { content } = sheet;
  if (content.kind === "references") return <ReferencesForm sheet={sheet} people={content.people} />;
  if (content.kind === "projects") return <ProjectsForm sheet={sheet} chosen={content.chosen} />;
  return <StatementForm sheet={sheet} parts={content.parts} />;
}

function Sheet({ sheet, back }: { sheet: SheetPage; back: string }) {
  const router = useRouter();
  const [deleting, setDeleting] = useState(false);
  useOnLeave(() => setDeleting(false));
  return (
    <div className="space-y-8">
      {/* React puts this in front of the page's own title, so tabs can be told apart. */}
      <title>{`${sheet.label} | Documents | Landswell`}</title>
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0 space-y-2">
          <h1 className="text-3xl font-bold tracking-tight text-fg [overflow-wrap:anywhere]">{sheet.label}</h1>
          <p className="text-fg-muted">
            <WhatItIs sheet={sheet} />
          </p>
        </div>
        <Button variant="ghost" size="sm" className="max-md:-ml-3" onClick={() => setDeleting(true)}>
          <Trash2 aria-hidden="true" />
          Delete
        </Button>
      </header>
      <FormOf sheet={sheet} />
      <DeleteSheet sheet={sheet} open={deleting} onOpenChange={setDeleting} onDeleted={() => router.replace(back)} />
    </div>
  );
}

/** A document that someone makes here: a list of references, a project sheet, or a text. */
export function SheetView({
  id,
  applicationId,
}: {
  id: string;
  /** The one they were getting ready when they came here. */
  applicationId?: string;
}) {
  const { data: sheet, error, refetch } = useSheet(id);
  const back = applicationId ? `/applications/${applicationId}#pack` : "/documents#sheets";
  return (
    <article className="space-y-6">
      <Link href={back} className="inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg">
        <ArrowLeft className="size-4" aria-hidden="true" />
        {applicationId ? "Back to the application" : "Back to documents"}
      </Link>
      {sheet ? (
        <Sheet key={sheet.id} sheet={sheet} back={back} />
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : (
        <div className="space-y-4">
          <Skeleton className="h-9 w-2/3" />
          <Skeleton className="h-4 w-1/3" />
          <Skeleton className="h-96 rounded-xl" />
        </div>
      )}
    </article>
  );
}
