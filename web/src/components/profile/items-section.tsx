"use client";

import { Pencil, Plus } from "lucide-react";
import { useId, useImperativeHandle, useRef, useState, type Ref } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { FieldError } from "@/components/ui/field";
import { useFocusSoon } from "@/components/ui/use-focus-soon";
import type { OwnEntry, ProfileItemInput } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { cn } from "@/lib/cn";
import { couldHaveDates } from "@/lib/own-sections";
import { errorForItem, KINDS, mostEntries, type EditableItem, type ListKind } from "@/lib/profile";

import { Entry, EntryMenu, type Source } from "./item-entry";
import { ItemForm, type ItemField, type ItemFormHandle, type ItemStart } from "./item-form";
import { OwnEntries } from "./own-entries";

/** For what's elsewhere on the page and leads to a field of an entry, or to a new one. */
export type ItemsHandle = {
  /** `entry` is for what has a place and dates in a section of their own. */
  open: (index: number, field: ItemField, word?: string | null, entry?: number) => void;
  add: (heading?: string) => void;
};

/**
 * One list on the profile, such as all jobs. Entries are edited in place, one at a time.
 *
 * `onSave` gets the whole new list. On the profile page that stores it. On the review page it
 * only changes the draft.
 */
export function ItemsSection({
  kind,
  items,
  onSave,
  onKeepOff,
  submitLabel = "Save",
  problems = {},
  onEditingChange,
  source,
  id,
  ref,
}: {
  kind: ListKind;
  items: EditableItem[];
  onSave: (items: EditableItem[]) => Promise<void> | void;
  /** Keep one off their CV, or put it on it again. */
  onKeepOff?: (item: EditableItem, off: boolean) => Promise<void>;
  submitLabel?: string;
  /** What's wrong with an entry, by its place in the list. */
  problems?: Record<number, string>;
  onEditingChange?: (editing: boolean) => void;
  /** For entries that came out of a CV. */
  source?: Source;
  id?: string;
  ref?: Ref<ItemsHandle>;
}) {
  const words = KINDS[kind];
  const isOwn = kind === "own";
  const [editing, setEditing] = useState<number | "new" | null>(null);
  // What's open under that section of their own, and not the section itself.
  const [inside, setInside] = useState<number | "new" | null>(null);
  // What a new one is called to begin with.
  const [heading, setHeading] = useState("");
  const [startAt, setStartAt] = useState<ItemStart | null>(null);
  // What someone did last, and could take back.
  const [last, setLast] = useState<
    | { did: "removed" | "kept off"; item: EditableItem; index: number }
    | { did: "removed"; item: OwnEntry; index: number; entry: number }
    | null
  >(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string>();
  const titleId = useId();
  const card = useRef<HTMLElement>(null);
  const focusSoon = useFocusSoon(card);
  const form = useRef<ItemFormHandle>(null);

  function edit(next: number | "new" | null, entry: number | "new" | null = null) {
    setEditing(next);
    setInside(entry);
    setHeading("");
    setStartAt(null);
    setError(undefined);
    onEditingChange?.(next !== null);
    const lines = typeof next === "number" ? items[next]?.lines : null;
    if (lines) source?.show(lines);
  }

  useImperativeHandle(ref, () => ({
    open(index, field, word, entry) {
      if (!items[index]) return;
      const isOpen = editing === index && inside === (entry ?? null);
      // The changes in another one would be gone.
      const isHeld = !isOpen && form.current?.hasChanges;
      if (!isOpen && !isHeld) edit(index, entry);
      setStartAt({ field: isHeld ? "save" : field, word });
    },
    add(next = "") {
      if (form.current?.hasChanges) return setStartAt({ field: "save" });
      edit("new");
      setHeading(next);
    },
  }));

  function close() {
    const back =
      editing === "new" ? "add" : inside === "new" ? `new-${editing}` : ["edit", editing, inside].filter((each) => each !== null).join("-");
    edit(null);
    // The form is gone, so the keyboard goes back to the button that opened it.
    focusSoon(`[data-focus="${back}"]`);
  }

  async function store(next: EditableItem[], index: number) {
    try {
      await onSave(next);
    } catch (reason) {
      throw errorForItem(reason, index, isOwn ? "sections" : "items");
    }
    setLast(null);
    close();
  }

  /** On top, where the latest job belongs. Of their own sections, none is the latest, and one with
   * only a heading goes on with what has a place and dates. */
  async function add(item: ProfileItemInput) {
    if (!isOwn) return store([item, ...items], 0);
    await store([...items, item], items.length);
    if (!item.highlights.length && couldHaveDates(item.title)) edit(items.length, "new");
  }

  const withEntries = (index: number, entries: OwnEntry[]) => items.with(index, { ...items[index], entries });

  async function storeEntries(index: number, entries: OwnEntry[], changed: number) {
    try {
      await store(withEntries(index, entries), index);
    } catch (reason) {
      throw errorForItem(reason, changed, "entries");
    }
  }

  function moveEntry(index: number, entry: number, step: -1 | 1) {
    const entries = [...(items[index].entries ?? [])];
    [entries[entry], entries[entry + step]] = [entries[entry + step], entries[entry]];
    setLast(null);
    void attempt(() => onSave(withEntries(index, entries)));
  }

  async function removeEntry(index: number, entry: number) {
    const entries = items[index].entries ?? [];
    if (await attempt(() => onSave(withEntries(index, entries.toSpliced(entry, 1))))) {
      setLast({ did: "removed", item: entries[entry], index, entry });
    }
  }

  function submit(index: number, changed: ProfileItemInput) {
    const next = [...items];
    next[index] = { ...changed, entries: items[index]?.entries, lines: items[index]?.lines, unsure: [] };
    return store(next, index);
  }

  /** Whether it worked. */
  async function attempt(change: () => Promise<void> | void): Promise<boolean> {
    setPending(true);
    setError(undefined);
    try {
      await change();
      return true;
    } catch (reason) {
      setError(messageOf(reason));
      return false;
    } finally {
      setPending(false);
    }
  }

  function move(index: number, step: -1 | 1) {
    const next = [...items];
    [next[index], next[index + step]] = [next[index + step], next[index]];
    setLast(null);
    void attempt(() => onSave(next));
  }

  async function remove(index: number) {
    const item = items[index];
    if (await attempt(() => onSave(items.filter((_, other) => other !== index)))) {
      setLast({ did: "removed", item, index });
    }
  }

  async function keepOff(index: number, off: boolean) {
    const item = items[index];
    if (await attempt(() => onKeepOff?.(item, off))) setLast(off ? { did: "kept off", item, index } : null);
  }

  async function undo() {
    if (!last) return;
    if (await attempt(() => takeBack(last))) setLast(null);
  }

  function takeBack(done: NonNullable<typeof last>) {
    const { index } = done;
    if ("entry" in done) return onSave(withEntries(index, (items[index].entries ?? []).toSpliced(done.entry, 0, done.item)));
    if (done.did === "removed") return onSave(items.toSpliced(index, 0, done.item));
    return onKeepOff?.(done.item, false);
  }

  const isEmpty = items.length === 0 && editing === null;
  const fresh =
    editing === "new" ? (
      <ItemForm
        key={heading}
        ref={form}
        kind={kind}
        item={null}
        heading={heading}
        taken={isOwn ? items.map(({ title }) => title) : undefined}
        startAt={startAt}
        submitLabel={submitLabel}
        onSubmit={add}
        onCancel={close}
      />
    ) : null;

  return (
    <Card ref={card} id={id} data-kind={kind} aria-labelledby={titleId} className="scroll-mt-24">
      <CardHeader
        id={titleId}
        title={words.heading}
        description={isOwn || isEmpty ? words.empty : undefined}
        alone={isEmpty}
        stacks={isOwn}
        action={
          editing === null && items.length < mostEntries(kind) ? (
            <Button variant="secondary" size="sm" onClick={() => edit("new")} disabled={pending} data-focus="add">
              <Plus aria-hidden="true" />
              {words.add}
            </Button>
          ) : null
        }
      />
      {fresh && !isOwn ? <div className={cn(items.length > 0 && "mb-6")}>{fresh}</div> : null}
      {items.length ? (
        <ol aria-label={words.heading}>
          {items.map((item, index) => (
            <li key={`${index}-${item.title}`} className="relative pb-8 pl-7 last:pb-0">
              {index < items.length - 1 ? (
                <span className="absolute left-[0.3125rem] top-3 h-full w-px bg-line" aria-hidden="true" />
              ) : null}
              <span
                className={cn(
                  "absolute left-0 top-1.5 size-[0.6875rem] rounded-full",
                  item.is_current ? "bg-hue" : "border-2 border-field bg-fill",
                )}
                aria-hidden="true"
              />
              {editing === index && inside === null ? (
                <ItemForm
                  ref={form}
                  kind={kind}
                  item={item}
                  taken={isOwn ? items.flatMap(({ title }, other) => (other === index ? [] : [title])) : undefined}
                  unsure={item.unsure}
                  startAt={startAt}
                  submitLabel={submitLabel}
                  onSubmit={(changed) => submit(index, changed)}
                  onCancel={close}
                />
              ) : (
                <Entry
                  kind={kind}
                  item={item}
                  problem={problems[index]}
                  source={source}
                  actions={
                    editing === null ? (
                      <>
                        <Button
                          variant="ghost"
                          size="icon"
                          disabled={pending}
                          onClick={() => edit(index)}
                          aria-label={`Edit ${item.title}`}
                          data-focus={`edit-${index}`}
                          data-problem={problems[index] ? "" : undefined}
                        >
                          <Pencil aria-hidden="true" />
                        </Button>
                        <EntryMenu
                          name={item.title}
                          isFirst={index === 0}
                          isLast={index === items.length - 1}
                          isOnCv={item.on_cv}
                          disabled={pending}
                          onMove={(step) => move(index, step)}
                          onKeepOff={onKeepOff && ((off) => void keepOff(index, off))}
                          onRemove={() => void remove(index)}
                        />
                      </>
                    ) : null
                  }
                />
              )}
              {isOwn && (editing !== index || inside !== null) ? (
                <OwnEntries
                  section={item.title}
                  index={index}
                  entries={item.entries ?? []}
                  editing={editing === index ? inside : null}
                  locked={editing !== null}
                  pending={pending}
                  startAt={startAt}
                  submitLabel={submitLabel}
                  form={form}
                  onEdit={(entry) => edit(index, entry)}
                  onStore={(entries, changed) => storeEntries(index, entries, changed)}
                  onMove={(entry, step) => moveEntry(index, entry, step)}
                  onRemove={(entry) => void removeEntry(index, entry)}
                  onCancel={close}
                />
              ) : null}
            </li>
          ))}
        </ol>
      ) : null}
      {fresh && isOwn ? <div className={cn(items.length > 0 && "mt-6")}>{fresh}</div> : null}
      <div role="status" aria-live="polite">
        {last && editing === null ? (
          <p className="mt-5 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line pt-4 text-sm text-fg-muted">
            <span className="[overflow-wrap:anywhere]">
              {last.did === "removed"
                ? `Removed ${last.item.title}.`
                : `${last.item.title} is off your CV${isOwn ? "." : ", and still counts for matches and letters."}`}
            </span>
            <button
              type="button"
              onClick={() => void undo()}
              disabled={pending}
              className="font-medium text-accent-text underline-offset-4 hover:underline"
            >
              Undo
            </button>
          </p>
        ) : null}
      </div>
      {error ? (
        <div className="mt-4">
          <FieldError>{error}</FieldError>
        </div>
      ) : null}
    </Card>
  );
}
