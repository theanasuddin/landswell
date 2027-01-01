"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { ArrowDown, ArrowUp, ArrowUpRight, Ellipsis, Eye, EyeOff, Trash2 } from "lucide-react";
import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { CheckNote } from "@/components/ui/check-note";
import { Chip } from "@/components/ui/chip";
import { Dotted } from "@/components/ui/dotted";
import { FieldError } from "@/components/ui/field";
import { menuContentClasses, menuItemClasses } from "@/components/ui/menu";
import type { LineRange } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { bareLink } from "@/lib/paper";
import { dateRange, whatToCheck, type EditableItem, type FormKind } from "@/lib/profile";

export function EntryMenu({
  name,
  isFirst,
  isLast,
  isOnCv = true,
  disabled = false,
  onMove,
  onKeepOff,
  onRemove,
}: {
  name: string;
  isFirst: boolean;
  isLast: boolean;
  isOnCv?: boolean;
  disabled?: boolean;
  onMove: (step: -1 | 1) => void;
  onKeepOff?: (off: boolean) => void;
  onRemove: () => void;
}) {
  return (
    <DropdownMenu.Root modal={false}>
      <DropdownMenu.Trigger asChild>
        <Button variant="ghost" size="icon" disabled={disabled} aria-label={`More for ${name}`}>
          <Ellipsis aria-hidden="true" />
        </Button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={4} className={cn(menuContentClasses, "[&_svg]:size-4")}>
          <DropdownMenu.Item disabled={isFirst} onSelect={() => onMove(-1)} className={menuItemClasses}>
            <ArrowUp aria-hidden="true" />
            Move up
          </DropdownMenu.Item>
          <DropdownMenu.Item disabled={isLast} onSelect={() => onMove(1)} className={menuItemClasses}>
            <ArrowDown aria-hidden="true" />
            Move down
          </DropdownMenu.Item>
          <DropdownMenu.Separator className="my-1 h-px bg-line" />
          {onKeepOff ? (
            <DropdownMenu.Item onSelect={() => onKeepOff(isOnCv)} className={menuItemClasses}>
              {isOnCv ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
              {isOnCv ? "Keep off my CV" : "Put on my CV"}
            </DropdownMenu.Item>
          ) : null}
          <DropdownMenu.Item onSelect={onRemove} className={menuItemClasses}>
            <Trash2 aria-hidden="true" />
            Remove
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

/** The lines of the CV that an entry came from. */
export type Source = {
  text: string[];
  /** Marks the lines in the panel next to the form. */
  show: (lines: LineRange) => void;
};

function SourceLines({ lines, source }: { lines: LineRange; source: Source }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="mt-2">
      <button
        type="button"
        onClick={() => {
          setOpen(!open);
          source.show(lines);
        }}
        className="rounded font-mono text-xs text-fg-muted underline decoration-dotted underline-offset-4 hover:text-fg"
      >
        {lines.first === lines.last ? `Line ${lines.first}` : `Lines ${lines.first} to ${lines.last}`} of your CV
      </button>
      {/* Narrow screens have no room for the panel, so the lines show up right here. */}
      {open ? (
        <p className="mt-2 whitespace-pre-line border-l-2 border-hue bg-hue/10 px-3 py-2 text-xs leading-relaxed text-fg [overflow-wrap:anywhere] lg:hidden">
          {source.text.slice(lines.first - 1, lines.last).join("\n")}
        </p>
      ) : null}
    </div>
  );
}

export function Entry({
  kind,
  item,
  problem,
  actions,
  source,
}: {
  kind: FormKind;
  item: EditableItem;
  problem?: string;
  actions: ReactNode;
  source?: Source;
}) {
  const dates = dateRange(item);
  const check = whatToCheck(kind, item.unsure);
  // On the CV, too, one line is a paragraph there and several are a list.
  const isParagraph = kind === "own" && item.highlights.length === 1;
  const isEmpty = kind === "own" && !item.highlights.length && !item.entries?.length;
  const Name = kind === "entry" ? "h4" : "h3";

  return (
    <>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 space-y-0.5">
          {dates ? <p className="font-mono text-xs text-fg-muted">{dates}</p> : null}
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <Name className="font-semibold leading-snug text-fg [overflow-wrap:anywhere]">{item.title}</Name>
            {item.on_cv ? null : <Chip>Not on your CV</Chip>}
          </div>
          {item.organization || item.location ? (
            <Dotted className="text-sm text-fg-muted">
              {item.organization}
              {item.location}
            </Dotted>
          ) : null}
        </div>
        <div className="-mr-1 -mt-1 flex shrink-0">{actions}</div>
      </div>
      {isParagraph ? (
        <p className="mt-1 text-sm leading-relaxed text-fg-muted [overflow-wrap:anywhere]">{item.highlights[0]}</p>
      ) : item.highlights.length ? (
        <ul className="mt-2 list-disc space-y-1 pl-4 text-sm leading-relaxed text-fg-muted marker:text-fg-muted/60">
          {item.highlights.map((point, index) => (
            <li key={index} className="[overflow-wrap:anywhere]">
              {point}
            </li>
          ))}
        </ul>
      ) : null}
      {isEmpty ? <p className="mt-1 text-sm text-fg-muted">Nothing under it yet, so it isn&apos;t on paper.</p> : null}
      {item.url ? (
        <a
          href={item.url}
          target="_blank"
          rel="noopener noreferrer"
          className="mt-2 flex w-fit max-w-full items-center gap-1 text-sm text-accent-text underline-offset-4 hover:underline"
        >
          <span className="truncate">{bareLink(item.url)}</span>
          <ArrowUpRight className="size-3.5 shrink-0" aria-hidden="true" />
          <span className="sr-only">(opens in a new tab)</span>
        </a>
      ) : null}
      {check ? (
        <p className="mt-2">
          <CheckNote>{check}</CheckNote>
        </p>
      ) : null}
      {problem ? (
        <div className="mt-2">
          <FieldError>{problem}</FieldError>
        </div>
      ) : null}
      {item.lines && source ? <SourceLines lines={item.lines} source={source} /> : null}
    </>
  );
}
