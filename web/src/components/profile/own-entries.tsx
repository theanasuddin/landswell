"use client";

import { Pencil, Plus } from "lucide-react";
import type { Ref } from "react";

import { Button } from "@/components/ui/button";
import type { OwnEntry } from "@/lib/api/client";
import { couldHaveDates, toOwnEntry } from "@/lib/own-sections";
import { KINDS, MAX_OWN_ENTRIES } from "@/lib/profile";

import { Entry, EntryMenu } from "./item-entry";
import { ItemForm, type ItemFormHandle, type ItemStart } from "./item-form";

/** What has a place and dates in a section of their own, such as seats on a board. */
export function OwnEntries({
  section,
  index,
  entries,
  editing,
  locked,
  pending,
  startAt,
  submitLabel,
  form,
  onEdit,
  onStore,
  onMove,
  onRemove,
  onCancel,
}: {
  /** What it's called, and its place among the others. */
  section: string;
  index: number;
  entries: OwnEntry[];
  /** The one that's open. */
  editing: number | "new" | null;
  /** Whether something else on the list is open. */
  locked: boolean;
  pending: boolean;
  startAt: ItemStart | null;
  submitLabel: string;
  form: Ref<ItemFormHandle>;
  onEdit: (entry: number | "new") => void;
  /** All of them, with the one that changed. */
  onStore: (entries: OwnEntry[], changed: number) => Promise<void>;
  onMove: (entry: number, step: -1 | 1) => void;
  onRemove: (entry: number) => void;
  onCancel: () => void;
}) {
  const canAdd = !locked && entries.length < MAX_OWN_ENTRIES && (entries.length > 0 || couldHaveDates(section));
  if (!entries.length && !canAdd && editing === null) return null;
  return (
    <div className="mt-4 space-y-5">
      {entries.length ? (
        <ol aria-label={`Under ${section}`} className="space-y-5 border-l border-line pl-4">
          {entries.map((entry, at) => {
            const item = { ...entry, on_cv: true };
            return (
              <li key={`${at}-${entry.title}`}>
                {editing === at ? (
                  <ItemForm
                    ref={form}
                    kind="entry"
                    item={item}
                    startAt={startAt}
                    submitLabel={submitLabel}
                    onSubmit={(changed) => onStore(entries.with(at, toOwnEntry(changed)), at)}
                    onCancel={onCancel}
                  />
                ) : (
                  <Entry
                    kind="entry"
                    item={item}
                    actions={
                      locked ? null : (
                        <>
                          <Button
                            variant="ghost"
                            size="icon"
                            disabled={pending}
                            onClick={() => onEdit(at)}
                            aria-label={`Edit ${entry.title}`}
                            data-focus={`edit-${index}-${at}`}
                          >
                            <Pencil aria-hidden="true" />
                          </Button>
                          <EntryMenu
                            name={entry.title}
                            isFirst={at === 0}
                            isLast={at === entries.length - 1}
                            isOnCv
                            disabled={pending}
                            onMove={(step) => onMove(at, step)}
                            onRemove={() => onRemove(at)}
                          />
                        </>
                      )
                    }
                  />
                )}
              </li>
            );
          })}
        </ol>
      ) : null}
      {editing === "new" ? (
        <ItemForm
          ref={form}
          kind="entry"
          item={null}
          startAt={startAt}
          submitLabel={submitLabel}
          onSubmit={(item) => onStore([...entries, toOwnEntry(item)], entries.length)}
          onCancel={onCancel}
        />
      ) : null}
      {canAdd ? (
        <Button
          variant="ghost"
          size="sm"
          disabled={pending}
          onClick={() => onEdit("new")}
          className="-ml-3"
          aria-label={`${KINDS.entry.add} under ${section}`}
          data-focus={`new-${index}`}
        >
          <Plus aria-hidden="true" />
          {KINDS.entry.add}
        </Button>
      ) : null}
    </div>
  );
}
