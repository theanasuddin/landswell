"use client";

import { Plus } from "lucide-react";
import { useId, useRef } from "react";

import { EntryMenu } from "@/components/profile/item-entry";
import { Button } from "@/components/ui/button";
import { describedBy, Field, Input, Textarea } from "@/components/ui/field";
import { useFocusSoon } from "@/components/ui/use-focus-soon";
import type { SheetPage, TextPart } from "@/lib/api/client";
import { LONGEST_TEXT, MOST_PARTS } from "@/lib/sheets";

import { SheetDesk } from "./sheet-desk";
import { useRows } from "./use-rows";

type Statement = { kind: "statement"; parts: TextPart[] };

/** A research plan, a personal statement, or anything else that's mostly words. */
export function StatementForm({ sheet, parts }: { sheet: SheetPage; parts: TextPart[] }) {
  const id = useId();
  const list = useRef<HTMLDivElement>(null);
  const focusSoon = useFocusSoon(list);
  const { rows, values, change, add, move, remove, startOver } = useRows(parts);
  const textHint = "An empty line begins a new paragraph. A line that begins with a hyphen becomes a point.";

  return (
    <SheetDesk<Statement>
      sheet={sheet}
      title="What it says"
      description="Check in the ad what they want in it, and how long it may be. A heading without a text isn't on paper yet."
      content={{ kind: "statement", parts: values.map((part) => ({ ...part, heading: part.heading?.trim() || null })) }}
      onDiscard={(last) => startOver(last.parts)}
    >
      <div ref={list} className="space-y-6">
        <ol aria-label="Parts" className="space-y-8">
          {rows.map(({ id: row, value }, index) => {
            const name = value.heading?.trim() || `Part ${index + 1}`;
            return (
              <li key={row} data-row={row} className="space-y-3">
                <div className="flex items-end gap-2">
                  <Field id={`${id}-${row}-heading`} label="Heading" optional className="min-w-0 flex-1">
                    <Input
                      id={`${id}-${row}-heading`}
                      value={value.heading ?? ""}
                      maxLength={200}
                      autoComplete="off"
                      onChange={(event) => change(row, { heading: event.target.value })}
                      className="font-medium"
                    />
                  </Field>
                  {rows.length > 1 ? (
                    <EntryMenu
                      name={name}
                      isFirst={index === 0}
                      isLast={index === rows.length - 1}
                      onMove={(step) => move(row, step)}
                      onRemove={() => {
                        remove(row);
                        focusSoon("[data-add]");
                      }}
                    />
                  ) : null}
                </div>
                <Field id={`${id}-${row}-text`} label={<span className="sr-only">Text of {name}</span>}>
                  <Textarea
                    id={`${id}-${row}-text`}
                    value={value.text}
                    maxLength={LONGEST_TEXT}
                    onChange={(event) => change(row, { text: event.target.value })}
                    className="min-h-32! field-sizing-content"
                    {...describedBy(id, { hint: textHint })}
                  />
                </Field>
              </li>
            );
          })}
        </ol>
        <p id={`${id}-hint`} className="text-xs leading-relaxed text-fg-muted">
          {textHint}
        </p>
        {rows.length < MOST_PARTS ? (
          <Button
            data-add
            size="sm"
            variant="secondary"
            onClick={() => focusSoon(`[data-row="${add({ heading: null, text: "" })}"] input`)}
          >
            <Plus aria-hidden="true" />
            Add a part
          </Button>
        ) : null}
      </div>
    </SheetDesk>
  );
}
