"use client";

import { Save } from "lucide-react";
import { useId } from "react";

import { PageRoom, Pages, PreviewStatus } from "@/components/design/preview";
import { DesignLink } from "@/components/design/design-link";
import { FileButtons } from "@/components/documents/file-buttons";
import { Button } from "@/components/ui/button";
import { CheckNote } from "@/components/ui/check-note";
import { LoadError } from "@/components/ui/load-error";
import { Skeleton } from "@/components/ui/skeleton";
import { countOf } from "@/lib/agent";
import { usePack } from "@/lib/api/attachments";
import type { SheetPage } from "@/lib/api/client";
import { useDownloadSheet, useSheetPages } from "@/lib/api/sheets";
import { inPages } from "@/lib/design";
import { askedOf } from "@/lib/sheets";

/** The pages as they come out, and the files to take along. */
export function SheetPreview({
  sheet,
  formId,
  dirty,
  saving,
}: {
  sheet: SheetPage;
  /** The form beside it. */
  formId: string;
  /** Whether there's something in the form that isn't saved. */
  dirty: boolean;
  saving: boolean;
}) {
  const titleId = useId();
  const { data, error, isFetching, refetch } = useSheetPages(sheet);
  const download = useDownloadSheet(sheet.id);
  const { data: pack } = usePack(sheet.made_for?.application);
  const most = askedOf(sheet, pack)?.most_pages;
  return (
    <aside aria-labelledby={titleId} className="min-w-0 space-y-5 lg:sticky lg:top-8">
      <div className="flex min-h-8 flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <h2 id={titleId} className="text-lg font-semibold text-fg">
          On paper
        </h2>
        {dirty && !sheet.is_empty ? (
          <Button type="submit" form={formId} size="sm" variant="secondary" disabled={saving}>
            <Save aria-hidden="true" />
            Save to see your changes
          </Button>
        ) : sheet.is_empty ? null : (
          <PreviewStatus working={isFetching} saved={false}>
            {data ? countOf(data.pages.length, "page") : null}
          </PreviewStatus>
        )}
      </div>
      {sheet.is_empty ? (
        <p className="rounded-lg border border-dashed border-field p-6 text-sm leading-relaxed text-fg-muted">
          Once you&apos;ve saved something, it stands here the way it comes out, in the design of your CV.
        </p>
      ) : (
        <>
          <PageRoom paper="a4">
            {data ? (
              <Pages pages={data.pages} title={sheet.label} what="document" working={isFetching} />
            ) : error ? (
              <LoadError error={error} onRetry={() => void refetch()} />
            ) : (
              <Skeleton className="aspect-(--ratio) w-full rounded-sm" />
            )}
          </PageRoom>
          {most && data && data.pages.length > most ? (
            <CheckNote>
              The ad wants {inPages(most)} at most, and this takes {inPages(data.pages.length)}.
            </CheckNote>
          ) : null}
          {data?.left_out.length ? (
            <CheckNote>
              Your typeface doesn&apos;t have {data.left_out.join(" ")}, so it&apos;s missing in the PDF. Word has it.
            </CheckNote>
          ) : null}
          <div className="space-y-2">
            <FileButtons download={download}>
              <DesignLink />
            </FileButtons>
            <p className="text-xs leading-relaxed text-fg-muted [overflow-wrap:anywhere]">
              {dirty ? "The files have what you saved last. " : null}The PDF is called {sheet.name}.pdf.
            </p>
          </div>
        </>
      )}
    </aside>
  );
}
