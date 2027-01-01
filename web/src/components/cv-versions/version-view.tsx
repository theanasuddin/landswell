"use client";

import { ArrowLeft, ArrowUpNarrowWide, LoaderCircle, Palette, Pencil, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useMemo, useState } from "react";

import { CvSheet } from "@/components/cv/cv-sheet";
import { FileButtons } from "@/components/documents/file-buttons";
import { ReadingButton } from "@/components/documents/reading";
import { Button, ButtonLink } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { CheckNote } from "@/components/ui/check-note";
import { LoadError } from "@/components/ui/load-error";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { CvVersionPage, CvVersions } from "@/lib/api/client";
import {
  useCvVersion,
  useCvVersionLength,
  useCvVersions,
  useDownloadCvVersion,
  useSortCvVersion,
} from "@/lib/api/cv-versions";
import { useMe } from "@/lib/api/queries";
import { usedLabel, workLabel } from "@/lib/cv-versions";
import { designHref, inPages } from "@/lib/design";

import { DeleteDialog, RenameDialog } from "./edit-version";

function TakeIt({ version }: { version: CvVersionPage }) {
  const titleId = useId();
  const { data: length } = useCvVersionLength(version.id);
  return (
    <Card aria-labelledby={titleId}>
      <CardHeader
        id={titleId}
        title="Take it with you"
        description={length ? `It takes ${inPages(length.pages)}.` : "As it is now, for no job in particular."}
      />
      {length?.at_most && length.pages > length.at_most ? (
        <CheckNote className="mb-4">
          You want {inPages(length.at_most)} at most, and it doesn&apos;t fit. Leave out what these jobs don&apos;t need.
        </CheckNote>
      ) : null}
      <FileButtons download={useDownloadCvVersion(version.id)}>
        <ReadingButton paper={{ show: "cv", version: version.id }} />
        <ButtonLink href={designHref(null)} size="sm" variant="ghost">
          <Palette aria-hidden="true" />
          Change the design
        </ButtonLink>
      </FileButtons>
    </Card>
  );
}

/** How a version goes with the profile, and what these jobs ask for. */
function HowItWorks({ version, work }: { version: CvVersionPage; work: string }) {
  const titleId = useId();
  const sort = useSortCvVersion(version.id);
  const isSorted = version.changes.some(({ kind }) => kind === "skills");
  return (
    <Card aria-labelledby={titleId}>
      <CardHeader
        id={titleId}
        title="It follows your profile"
        description="The pencil beside a line changes it here only. Everything else comes from your profile, so a new job or a corrected date there is on this version too."
        alone={!work || isSorted}
      />
      {work && !isSorted ? (
        <div className="space-y-3">
          <Button size="sm" variant="secondary" disabled={sort.isPending} onClick={() => sort.mutate()}>
            {sort.isPending ? (
              <LoaderCircle className="animate-spin" aria-hidden="true" />
            ) : (
              <ArrowUpNarrowWide aria-hidden="true" />
            )}
            Put first what these jobs ask for
          </Button>
          <p role="status" className="text-sm leading-relaxed text-fg-muted empty:sr-only">
            {sort.isSuccess ? "Your skills are in the best order for them already." : null}
          </p>
          <Problem error={sort.error} />
        </div>
      ) : null}
    </Card>
  );
}

function Version({ version, known }: { version: CvVersionPage; known: CvVersions }) {
  const router = useRouter();
  const me = useMe();
  const of = useMemo(() => ({ version: version.id }), [version.id]);
  const [asking, setAsking] = useState<"rename" | "delete" | null>(null);
  useOnLeave(() => setAsking(null));
  const work = workLabel(version.roles, known.work);
  return (
    <div data-wide className="space-y-8">
      {/* React puts this in front of the page's own title, so tabs can be told apart. */}
      <title>{`${version.name} | Documents | Landswell`}</title>
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0 space-y-2">
          <h1 className="text-3xl font-bold tracking-tight text-fg [overflow-wrap:anywhere]">{version.name}</h1>
          <p className="text-fg-muted">
            A version of your CV {work ? `for ${work}` : "for the jobs you pick it for"}, and {usedLabel(version)}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" onClick={() => setAsking("rename")}>
            <Pencil aria-hidden="true" />
            Name and jobs
          </Button>
          <Button variant="ghost" size="sm" onClick={() => setAsking("delete")}>
            <Trash2 aria-hidden="true" />
            Delete
          </Button>
        </div>
      </header>
      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="relative min-w-0">
          <h2 className="sr-only">What it says</h2>
          {me.data ? (
            <CvSheet of={of} cv={version} profile={me.data.profile} />
          ) : (
            <Skeleton className="h-96 rounded-lg" />
          )}
        </div>
        <aside className="min-w-0 space-y-6 xl:sticky xl:top-8">
          <TakeIt version={version} />
          <HowItWorks version={version} work={work} />
        </aside>
      </div>
      <RenameDialog
        key={asking === "rename" ? "open" : "closed"}
        version={version}
        known={known}
        open={asking === "rename"}
        onOpenChange={(open) => setAsking(open ? "rename" : null)}
      />
      <DeleteDialog
        version={version}
        open={asking === "delete"}
        onOpenChange={(open) => setAsking(open ? "delete" : null)}
        onGone={() => router.replace("/documents")}
      />
    </div>
  );
}

/** One version of someone's CV, to read and to change. */
export function VersionView({ id }: { id: string }) {
  const version = useCvVersion(id);
  const known = useCvVersions();
  const error = version.error ?? known.error;
  return (
    <article className="space-y-6">
      <Link
        href="/documents"
        className="inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        Back to documents
      </Link>
      {version.data && known.data ? (
        <Version version={version.data} known={known.data} />
      ) : error ? (
        <LoadError error={error} onRetry={() => void Promise.all([version.refetch(), known.refetch()])} />
      ) : (
        <div className="space-y-4">
          <Skeleton className="h-9 w-2/3" />
          <Skeleton className="h-4 w-1/3" />
          <Skeleton className="h-96 rounded-lg" />
        </div>
      )}
    </article>
  );
}
