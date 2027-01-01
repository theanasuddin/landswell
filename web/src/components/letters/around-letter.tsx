"use client";

import { LoaderCircle, Pencil } from "lucide-react";
import { useId, useRef, useState, type FormEvent } from "react";

import { useUnsavedWarning } from "@/components/forms/use-unsaved-warning";
import { Button } from "@/components/ui/button";
import { describedBy, Field, Input, Textarea } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useFocusSoon } from "@/components/ui/use-focus-soon";
import type { LetterFrame, WrittenText } from "@/lib/api/client";
import { useAroundLetter } from "@/lib/api/texts";
import { frameSays } from "@/lib/letters";

const MOST_LINES = 5;

function FrameForm({
  frame,
  pending,
  error,
  onSave,
  onCancel,
}: {
  frame: LetterFrame;
  pending: boolean;
  error: Error | null;
  onSave: (frame: Pick<LetterFrame, "subject" | "address" | "own" | "lists_files">) => void;
  onCancel: () => void;
}) {
  const id = useId();
  const [subject, setSubject] = useState(frame.subject);
  const [address, setAddress] = useState(frame.address.join("\n"));
  const [own, setOwn] = useState(frame.own);
  const [listsFiles, setListsFiles] = useState(frame.lists_files);
  const changed =
    subject !== frame.subject ||
    address !== frame.address.join("\n") ||
    own !== frame.own ||
    listsFiles !== frame.lists_files;
  useUnsavedWarning(changed && !pending);
  const lines = address.split("\n").filter((line) => line.trim());
  const tooMany = lines.length > MOST_LINES;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!pending && !tooMany) onSave({ subject, address: lines, own, lists_files: listsFiles });
  }

  return (
    <form onSubmit={submit} className="space-y-4 rounded-lg p-4 ring-1 ring-line">
      <Field id={`${id}-subject`} label="Subject line" optional>
        <Input
          id={`${id}-subject`}
          value={subject}
          maxLength={160}
          placeholder={frame.usual_subject}
          onChange={(event) => setSubject(event.target.value)}
        />
      </Field>
      <Field
        id={`${id}-address`}
        label="Who it's addressed to"
        optional
        hint="With a name or a street, if you know them."
        error={tooMany ? `There's room for ${MOST_LINES} lines.` : undefined}
      >
        <Textarea
          id={`${id}-address`}
          {...describedBy(`${id}-address`, { hint: true, error: tooMany })}
          value={address}
          maxLength={500}
          placeholder={frame.usual_address.join("\n")}
          onChange={(event) => setAddress(event.target.value)}
          className="min-h-16! field-sizing-content"
        />
      </Field>
      <Field
        id={`${id}-own`}
        label="A paragraph of your own"
        optional
        hint="It goes in at the end, before the goodbye, just as you type it. No model reads it, so it's the place for what you'd like to earn or when you could start."
      >
        <Textarea
          id={`${id}-own`}
          aria-describedby={`${id}-own-hint`}
          value={own}
          maxLength={1_500}
          placeholder="I'd like to earn 4,300 euros a month, and I could start on 1 March."
          onChange={(event) => setOwn(event.target.value)}
          className="min-h-20! field-sizing-content"
        />
      </Field>
      <label className="flex w-fit cursor-pointer items-start gap-2.5 text-sm leading-relaxed text-fg">
        <input
          type="checkbox"
          checked={listsFiles}
          onChange={(event) => setListsFiles(event.target.checked)}
          className="mt-0.5 size-4 shrink-0 accent-accent-fill"
        />
        <span>
          List what goes along
          <span className="block text-xs text-fg-muted">
            A line at the foot of the page names your CV and the other documents under What to send.
          </span>
        </span>
      </label>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="sm" disabled={pending || tooMany}>
          {pending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          Save
        </Button>
        <Button size="sm" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </div>
      <Problem error={error} />
    </form>
  );
}

/** What stands on the page around a letter's text. It's theirs alone: no draft changes it, and no
 * model reads it. */
export function AroundLetter({ applicationId, letter }: { applicationId: string; letter: WrittenText }) {
  const save = useAroundLetter(applicationId, letter.id);
  const [editing, setEditing] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const focusSoon = useFocusSoon(box);
  const frame = letter.around;
  if (!frame) return null;
  const close = () => {
    setEditing(false);
    save.reset();
    focusSoon("button");
  };
  if (editing) {
    return (
      <div ref={box}>
        <FrameForm
          frame={frame}
          pending={save.isPending}
          error={save.error}
          onSave={(changed) => save.mutate(changed, { onSuccess: close })}
          onCancel={close}
        />
      </div>
    );
  }
  return (
    <div
      ref={box}
      className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3 text-sm leading-relaxed"
    >
      <div className="min-w-0 flex-1 basis-60 space-y-2 text-fg-muted">
        {frame.own ? (
          <p className="whitespace-pre-line border-l border-line pl-3 text-fg [overflow-wrap:anywhere]">{frame.own}</p>
        ) : null}
        <p className="[overflow-wrap:anywhere]">{frameSays(frame)}</p>
      </div>
      <Button size="sm" variant="ghost" onClick={() => setEditing(true)}>
        <Pencil aria-hidden="true" />
        {frame.subject || frame.address.length || frame.own || frame.lists_files ? "Change it" : "Add to the page"}
      </Button>
    </div>
  );
}
