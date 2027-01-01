"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Copy, LoaderCircle } from "lucide-react";
import Link from "next/link";
import { useId, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { DialogPanel } from "@/components/ui/dialog";
import { Problem } from "@/components/ui/problem";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { CvForJob, CvVersionPage } from "@/lib/api/client";
import { useAddCvVersion, useCvVersions, useMakeVersionLike } from "@/lib/api/cv-versions";
import { nameFor, startOf, versionHref } from "@/lib/cv-versions";

import { VersionForm } from "./version-form";

/** Keep what they did to a CV for one job, so that the next job of its kind starts from there. */
export function KeepAsVersion({ applicationId, cv }: { applicationId: string; cv: CvForJob }) {
  const titleId = useId();
  const first = useRef<HTMLInputElement>(null);
  const { data: known } = useCvVersions();
  const add = useAddCvVersion();
  const makeLike = useMakeVersionLike(applicationId);
  const [open, setOpen] = useState(false);
  // What they kept last, and when this CV had changed last. Another change makes it old news. An
  // update takes what was changed here along, so nothing is left to keep.
  const [kept, setKept] = useState<{ page: CvVersionPage; at: string | null; isNew: boolean } | null>(null);
  useOnLeave(() => {
    setOpen(false);
    setKept(null);
  });
  const { accepted, status, start } = cv;
  const from = startOf(start);
  const said = kept && (!accepted || kept.at === cv.updated_at) ? kept : null;
  if (!known || !(accepted || said) || status === "writing") return null;
  const isFull = known.items.length >= known.at_most;

  return (
    <Card aria-labelledby={titleId}>
      <CardHeader
        id={titleId}
        title="Keep it for more jobs"
        description={
          from
            ? `Take what you changed here into ${from.name}, or make another version out of it.`
            : "Make a version of your CV out of this one, and the next job of this kind starts from it."
        }
      />
      <div className="flex flex-wrap gap-2">
        {from ? (
          <Button
            size="sm"
            variant="secondary"
            disabled={makeLike.isPending || !accepted}
            onClick={() =>
              makeLike.mutate(from.id, { onSuccess: (page) => setKept({ page, at: cv.updated_at, isNew: false }) })
            }
          >
            {makeLike.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
            <span className="truncate">Update {from.name}</span>
          </Button>
        ) : null}
        {isFull ? null : (
          <Dialog.Root
            open={open}
            onOpenChange={(next) => {
              setOpen(next);
              if (!next) add.reset();
            }}
          >
            <Dialog.Trigger asChild>
              <Button size="sm" variant={from ? "ghost" : "secondary"}>
                <Copy aria-hidden="true" />
                Keep as a version
              </Button>
            </Dialog.Trigger>
            <DialogPanel
              title="Keep this CV as a version"
              description="It has what this CV has now. What you change on it later changes nothing here."
              first={first}
            >
              <VersionForm
                known={known}
                start={{ name: nameFor(start.roles, known), roles: start.roles }}
                save="Keep it"
                pending={add.isPending}
                error={add.error}
                first={first}
                onSave={(body) =>
                  add.mutate(
                    { ...body, application: applicationId },
                    {
                      onSuccess: (page) => {
                        setKept({ page, at: cv.updated_at, isNew: true });
                        setOpen(false);
                      },
                    },
                  )
                }
              />
            </DialogPanel>
          </Dialog.Root>
        )}
      </div>
      {isFull ? (
        <p className="mt-3 text-sm leading-relaxed text-fg-muted">
          There&apos;s room for {known.at_most} versions, and you have that many.
        </p>
      ) : null}
      <Problem error={makeLike.error} />
      <p role="status" className="mt-3 text-sm leading-relaxed text-fg-muted empty:sr-only">
        {said ? (
          <>
            {said.isNew ? "You can find it under Documents: " : "It says the same now: "}
            <Link
              href={versionHref(said.page.id)}
              className="font-medium text-accent-text underline-offset-4 hover:underline"
            >
              {said.page.name}
            </Link>
          </>
        ) : null}
      </p>
    </Card>
  );
}
