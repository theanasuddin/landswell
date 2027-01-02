"use client";

import { Command } from "cmdk";
import { Check, LoaderCircle } from "lucide-react";
import type { ReactNode } from "react";

import { Chip } from "@/components/ui/chip";

export const groupClasses =
  "[&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:pb-1.5 [&_[cmdk-group-heading]]:pt-4 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:text-fg-muted";
export const itemClasses =
  "flex cursor-pointer select-none items-start gap-3 rounded-lg px-3 py-2.5 text-sm ring-inset ring-hue/60 data-[selected=true]:bg-hue/10 data-[selected=true]:ring-1";

/** One model in a list to pick from. */
export function ModelRow({
  value,
  title,
  about,
  mark,
  strength,
  chosen = false,
  pending = false,
  words = [],
  onPick,
}: {
  value: string;
  title: string;
  about?: ReactNode;
  /** What it stands out for. */
  mark?: string;
  /** Its number, and how it compares to the strongest, from 0 to 1. */
  strength?: { number: number; share: number };
  chosen?: boolean;
  pending?: boolean;
  /** What else to find it by. */
  words?: string[];
  onPick: () => void;
}) {
  return (
    <Command.Item value={value} keywords={[title, ...words]} onSelect={onPick} className={itemClasses}>
      <span className="mt-0.5 size-4 shrink-0" aria-hidden="true">
        {pending ? (
          <LoaderCircle className="size-4 animate-spin text-fg-muted" />
        ) : chosen ? (
          <Check className="size-4 text-accent-text" />
        ) : null}
      </span>
      <span className="min-w-0 flex-1 space-y-0.5">
        <span className="flex flex-wrap items-center gap-x-2 gap-y-1 font-medium text-fg [overflow-wrap:anywhere]">
          {title} {chosen ? <span className="sr-only">(your choice)</span> : null}{" "}
          {mark ? <Chip className="font-normal text-fg!">{mark}</Chip> : null}
        </span>{" "}
        {about ? (
          <span className="block text-xs leading-relaxed text-fg-muted [overflow-wrap:anywhere]">{about}</span>
        ) : null}
      </span>{" "}
      {strength ? (
        <span className="mt-0.5 flex shrink-0 items-center gap-2 text-xs tabular-nums text-fg-muted">
          <span className="sr-only">Strength</span> {strength.number}
          <span className="h-1 w-10 overflow-hidden rounded-full bg-line" aria-hidden="true">
            <span className="block h-full rounded-full bg-fg/70" style={{ width: `${strength.share * 100}%` }} />
          </span>
        </span>
      ) : null}
    </Command.Item>
  );
}
