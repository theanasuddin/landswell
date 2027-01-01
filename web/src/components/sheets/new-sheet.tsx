"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { LoaderCircle, PenLine, Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useId, useRef, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { SingleChoiceChips } from "@/components/ui/choice-chips";
import { DialogPanel } from "@/components/ui/dialog";
import { describedBy, Field, Input } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { SheetKind } from "@/lib/api/client";
import { useMakeSheet, useSheets } from "@/lib/api/sheets";
import { begun, LONGEST_TITLE, SHEET_KINDS, sheetHref } from "@/lib/sheets";

const ELSE = "something else";

/** Which document it is to be, and on to its page. */
function NewSheetForm({
  application,
  text,
}: {
  application?: string;
  /** What's in it already. */
  text?: string;
}) {
  const id = useId();
  const router = useRouter();
  const make = useMakeSheet();
  const { data: known } = useSheets();
  const [kind, setKind] = useState<SheetKind>(text === undefined ? "references" : "statement");
  // The one they picked, and the name they gave it.
  const [start, setStart] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [tried, setTried] = useState(false);
  const starts = known?.starts ?? [];
  const isText = kind === "statement";
  const error = tried && isText && !title.trim() ? "Say what it is." : undefined;
  // People who speak for them are the same for every employer.
  const isForAll = !application || kind === "references";
  const isFull = known ? known.items.length >= known.at_most : false;

  function submit(event: FormEvent) {
    event.preventDefault();
    setTried(true);
    if ((isText && !title.trim()) || make.isPending) return;
    make.mutate(
      {
        kind,
        ...(isForAll ? {} : { application }),
        along: application,
        ...(isText ? { title: title.trim(), content: begun(title, starts, text) } : {}),
      },
      { onSuccess: (sheet) => router.push(sheetHref(sheet.id, application)) },
    );
  }

  return (
    <form onSubmit={submit} noValidate className="grid grid-cols-1 gap-6">
      {text === undefined ? (
        <div className="space-y-3">
          <SingleChoiceChips
            name={`${id}-kind`}
            legend="What is it?"
            options={SHEET_KINDS}
            value={kind}
            onChange={(next) => next && setKind(next)}
          />
          <p className="text-sm leading-relaxed text-fg-muted">
            {SHEET_KINDS.find(({ value }) => value === kind)?.what}{" "}
            {application
              ? isForAll
                ? "It's there for your other applications, too."
                : "This one is only for this job."
              : null}
          </p>
        </div>
      ) : null}
      {isText ? (
        <div className="space-y-5">
          {starts.length ? (
            <SingleChoiceChips
              name={`${id}-start`}
              legend="Which one?"
              options={[...starts.map((each) => ({ value: each.title, label: each.title })), { value: ELSE, label: "Something else" }]}
              value={start}
              onChange={(next) => {
                setStart(next);
                setTitle(next === ELSE ? "" : (next ?? ""));
              }}
            />
          ) : null}
          <Field
            id={`${id}-title`}
            label="Title"
            hint="It stands on top, and the file is called that."
            error={error}
          >
            <Input
              id={`${id}-title`}
              value={title}
              maxLength={LONGEST_TITLE}
              placeholder="Why I teach"
              autoComplete="off"
              onChange={(event) => setTitle(event.target.value)}
              {...describedBy(`${id}-title`, { hint: true, error })}
            />
          </Field>
        </div>
      ) : null}
      <Problem error={make.error} />
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={make.isPending || isFull}>
          {make.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          Make it
        </Button>
        {isFull ? <p className="text-sm text-fg-muted">You have {known?.at_most} already. Delete one first.</p> : null}
      </div>
    </form>
  );
}

/** The dialog alone, for whatever opens it. */
export function NewSheetDialog({
  open,
  onOpenChange,
  application,
  text,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** The job it's for. Without one, it's good for any. */
  application?: string;
  text?: string;
}) {
  const panel = useRef<HTMLDivElement>(null);
  useOnLeave(() => {
    if (open) onOpenChange(false);
  });
  const what =
    text === undefined
      ? "It gets the design of your CV and a proper file name."
      : "It gets the design of your CV and a file of its own. The answer stays where it is.";
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <DialogPanel
        title={text === undefined ? "New document" : "Make a document of it"}
        description={what}
        first={panel}
      >
        <div ref={panel} tabIndex={-1} className="outline-none">
          <NewSheetForm application={application} text={text} />
        </div>
      </DialogPanel>
    </Dialog.Root>
  );
}

/** A button that makes another document. */
export function NewSheetButton({ application, quiet }: { application?: string; quiet?: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button size="sm" variant={quiet ? "ghost" : "secondary"} onClick={() => setOpen(true)}>
        {quiet ? <PenLine aria-hidden="true" /> : <Plus aria-hidden="true" />}
        {quiet ? "Make a document" : "New document"}
      </Button>
      <NewSheetDialog open={open} onOpenChange={setOpen} application={application} />
    </>
  );
}
