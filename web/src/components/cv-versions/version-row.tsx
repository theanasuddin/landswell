"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Download, Ellipsis, FileUser, Pencil, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { menuContentClasses, menuItemClasses } from "@/components/ui/menu";
import { Problem } from "@/components/ui/problem";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { CvVersion, CvVersions } from "@/lib/api/client";
import { useDownloadCvVersion } from "@/lib/api/cv-versions";
import { cn } from "@/lib/cn";
import { usedLabel, versionHref, workLabel } from "@/lib/cv-versions";

import { DeleteDialog, RenameDialog } from "./edit-version";

/** A version in the list of CVs. */
export function VersionRow({ version, known }: { version: CvVersion; known: CvVersions }) {
  const [asking, setAsking] = useState<"rename" | "delete" | null>(null);
  const download = useDownloadCvVersion(version.id);
  useOnLeave(() => setAsking(null));
  const work = workLabel(version.roles, known.work);
  return (
    <li className="group relative flex items-start gap-4 rounded-xl bg-surface/50 p-4 ring-1 ring-line transition-colors hover:bg-surface hover:ring-hue/50 md:px-5">
      <FileUser className="mt-0.5 size-5 shrink-0 text-fg-muted" aria-hidden="true" />
      <div className="min-w-0 flex-1 space-y-1">
        <h3 className="font-semibold leading-snug text-fg [overflow-wrap:anywhere] group-hover:text-accent-text">
          <Link href={versionHref(version.id)} className="after:absolute after:inset-0 after:rounded-xl">
            {version.name}
          </Link>
        </h3>
        <p className="text-sm text-fg-muted">
          {work ? `For ${work}` : "For the jobs you pick it for"}, and {usedLabel(version)}
        </p>
        <Problem error={download.error} />
      </div>
      <DropdownMenu.Root modal={false}>
        <DropdownMenu.Trigger asChild>
          <Button variant="ghost" size="icon" className="relative z-10 -mr-1 -mt-1" aria-label={`More for ${version.name}`}>
            <Ellipsis aria-hidden="true" />
          </Button>
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content align="end" sideOffset={4} className={cn(menuContentClasses, "[&_svg]:size-4")}>
            <DropdownMenu.Item onSelect={() => download.mutate("pdf")} className={menuItemClasses}>
              <Download aria-hidden="true" />
              Download PDF
            </DropdownMenu.Item>
            <DropdownMenu.Item onSelect={() => download.mutate("word")} className={menuItemClasses}>
              <Download aria-hidden="true" />
              Download for Word
            </DropdownMenu.Item>
            <DropdownMenu.Item onSelect={() => setAsking("rename")} className={menuItemClasses}>
              <Pencil aria-hidden="true" />
              Name and jobs
            </DropdownMenu.Item>
            <DropdownMenu.Item onSelect={() => setAsking("delete")} className={menuItemClasses}>
              <Trash2 aria-hidden="true" />
              Delete
            </DropdownMenu.Item>
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      <RenameDialog
        // What was typed and not saved is gone the next time.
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
      />
    </li>
  );
}
