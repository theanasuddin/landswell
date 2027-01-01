"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { Download, Ellipsis, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { KindIcon } from "@/components/attachments/kind-icon";
import { Button } from "@/components/ui/button";
import { Dotted } from "@/components/ui/dotted";
import { menuContentClasses, menuItemClasses } from "@/components/ui/menu";
import { Problem } from "@/components/ui/problem";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { Sheet } from "@/lib/api/client";
import { useDownloadSheet } from "@/lib/api/sheets";
import { cn } from "@/lib/cn";
import { postedPhrase } from "@/lib/jobs";
import { sheetHref } from "@/lib/sheets";

import { DeleteSheet } from "./sheet-actions";

/** A document that they made, in the list. */
export function SheetRow({ sheet }: { sheet: Sheet }) {
  const [deleting, setDeleting] = useState(false);
  const download = useDownloadSheet(sheet.id);
  useOnLeave(() => setDeleting(false));
  return (
    <li className="group relative flex items-start gap-4 rounded-xl bg-surface/50 p-4 ring-1 ring-line transition-colors hover:bg-surface hover:ring-hue/50 md:px-5">
      <KindIcon kind={sheet.kind} className="mt-0.5 size-5 shrink-0 text-fg-muted" />
      <div className="min-w-0 flex-1 space-y-1">
        <h3 className="font-semibold leading-snug text-fg [overflow-wrap:anywhere] group-hover:text-accent-text">
          <Link href={sheetHref(sheet.id)} className="after:absolute after:inset-0 after:rounded-xl">
            {sheet.label}
          </Link>
        </h3>
        <Dotted className="text-sm text-fg-muted">
          {sheet.made_for ? `For ${sheet.made_for.company}` : null}
          {sheet.is_empty ? <span className="font-medium text-warning">Nothing in it yet</span> : sheet.says}
          {`last changed ${postedPhrase(sheet.updated_at)}`}
        </Dotted>
        <Problem error={download.error} />
      </div>
      <DropdownMenu.Root modal={false}>
        <DropdownMenu.Trigger asChild>
          <Button variant="ghost" size="icon" className="relative z-10 -mr-1 -mt-1" aria-label={`More for ${sheet.label}`}>
            <Ellipsis aria-hidden="true" />
          </Button>
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content align="end" sideOffset={4} className={cn(menuContentClasses, "[&_svg]:size-4")}>
            {sheet.is_empty ? null : (
              <>
                <DropdownMenu.Item onSelect={() => download.mutate("pdf")} className={menuItemClasses}>
                  <Download aria-hidden="true" />
                  Download PDF
                </DropdownMenu.Item>
                <DropdownMenu.Item onSelect={() => download.mutate("word")} className={menuItemClasses}>
                  <Download aria-hidden="true" />
                  Download for Word
                </DropdownMenu.Item>
              </>
            )}
            <DropdownMenu.Item onSelect={() => setDeleting(true)} className={menuItemClasses}>
              <Trash2 aria-hidden="true" />
              Delete
            </DropdownMenu.Item>
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      <DeleteSheet sheet={sheet} open={deleting} onOpenChange={setDeleting} />
    </li>
  );
}
