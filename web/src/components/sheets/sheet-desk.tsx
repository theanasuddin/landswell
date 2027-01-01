"use client";

import { useId, useState, type FormEvent, type ReactNode } from "react";

import { FormFooter } from "@/components/forms/form-footer";
import { useSavedFlash } from "@/components/forms/use-saved-flash";
import { useUnsavedWarning } from "@/components/forms/use-unsaved-warning";
import { Card, CardHeader } from "@/components/ui/card";
import { describedBy, Field, Input } from "@/components/ui/field";
import { usePack } from "@/lib/api/attachments";
import type { SheetContent, SheetPage } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useSaveSheet } from "@/lib/api/sheets";
import { askedOf, LONGEST_TITLE } from "@/lib/sheets";

import { SheetPreview } from "./sheet-preview";

/** What every document has: a name, something in it, a button to save it, and its pages beside it. */
export function SheetDesk<Content extends SheetContent>({
  sheet,
  title,
  description,
  usual,
  content,
  isRight = true,
  onWrong,
  onDiscard,
  children,
}: {
  sheet: SheetPage;
  /** What the form is about, and how to do it well. */
  title: string;
  description: string;
  /** What it's called on paper when they don't say. Without it, they have to. */
  usual?: string;
  /** What the form says now. */
  content: Content;
  /** Whether that can be saved. */
  isRight?: boolean;
  /** They wanted to save it, and it wasn't right. */
  onWrong?: () => void;
  /** Back to what was saved last. */
  onDiscard: (content: Content) => void;
  children: ReactNode;
}) {
  const id = useId();
  const titleId = useId();
  const save = useSaveSheet(sheet.id);
  const { data: pack } = usePack(sheet.made_for?.application);
  const asked = askedOf(sheet, pack);
  const [saved, flash] = useSavedFlash();
  const [name, setName] = useState(sheet.title ?? "");
  const [tried, setTried] = useState(false);
  const now = JSON.stringify({ name, content });
  const [kept, setKept] = useState(now);
  const dirty = now !== kept;
  useUnsavedWarning(dirty);
  const noName = !usual && !name.trim();
  const error = tried && noName ? "Say what it is, such as a research plan." : undefined;
  const hint = "It stands on top, and the file is called that.";

  function submit(event: FormEvent) {
    event.preventDefault();
    setTried(true);
    if (!isRight) onWrong?.();
    if (noName || !isRight || save.isPending) return;
    save.mutate(
      { title: name.trim() || null, content },
      {
        onSuccess: () => {
          setKept(now);
          setTried(false);
          flash();
        },
      },
    );
  }

  function discard() {
    const last = JSON.parse(kept) as { name: string; content: Content };
    setName(last.name);
    onDiscard(last.content);
    setTried(false);
    save.reset();
  }

  return (
    <div
      data-wide
      className="grid grid-cols-1 items-start gap-x-10 gap-y-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,24rem)] xl:grid-cols-[minmax(0,1fr)_minmax(0,28rem)]"
    >
      <Card aria-labelledby={titleId}>
        <CardHeader id={titleId} title={title} description={description} />
        {asked ? (
          <blockquote className="mb-6 border-l border-line pl-3 text-sm leading-relaxed text-fg-muted [overflow-wrap:anywhere]">
            <span className="text-fg">The ad says:</span> “{asked.line}”
          </blockquote>
        ) : null}
        <form id={id} onSubmit={submit} noValidate>
          <Field id={`${id}-name`} label="Title" hint={hint} error={error} optional={Boolean(usual)} className="mb-6">
            <Input
              id={`${id}-name`}
              value={name}
              maxLength={LONGEST_TITLE}
              placeholder={usual ?? "Research plan"}
              autoComplete="off"
              onChange={(event) => setName(event.target.value)}
              {...describedBy(`${id}-name`, { hint, error })}
            />
          </Field>
          {children}
          <FormFooter
            dirty={dirty}
            saving={save.isPending}
            saved={saved}
            error={messageOf(save.error) ?? null}
            onDiscard={discard}
          />
        </form>
      </Card>
      <SheetPreview sheet={sheet} formId={id} dirty={dirty} saving={save.isPending} />
    </div>
  );
}
