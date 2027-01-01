"use client";

import { CircleCheck, Download, LoaderCircle, Pencil, Send, Trash2, Undo2 } from "lucide-react";
import { useId, useState, type FormEvent } from "react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { BeingWritten, WritingProblem } from "@/components/letters/being-written";
import { TextView } from "@/components/letters/text-view";
import { Button } from "@/components/ui/button";
import { CopyButton } from "@/components/ui/copy-button";
import { Field, Input } from "@/components/ui/field";
import { Fold } from "@/components/ui/fold";
import { Problem } from "@/components/ui/problem";
import { useDownloadPack, usePack } from "@/lib/api/attachments";
import type { ApplicationDetail, Contacts, EmailHead, WrittenText, WrittenTexts } from "@/lib/api/client";
import { useAddressEmail, useSentEmail } from "@/lib/api/outreach";
import { useText, useWriteAnswer } from "@/lib/api/texts";
import { momentLabel } from "@/lib/applications";
import { goToCard } from "@/lib/go-to";
import { aboutPerson, calledOf, kindOf } from "@/lib/outreach";

import { OpenMail } from "./open-mail";
import { RecipientPicker } from "./recipient-picker";

/** To whom it goes and what stands above it. */
function Head({
  applicationId,
  text: { id },
  email,
  contacts,
}: {
  applicationId: string;
  text: WrittenText;
  email: EmailHead;
  contacts: Contacts;
}) {
  const field = useId();
  const change = useAddressEmail(applicationId, id);
  const [draft, setDraft] = useState<Pick<EmailHead, "to" | "subject"> | null>(null);

  if (draft) {
    const submit = (event: FormEvent) => {
      event.preventDefault();
      if (draft.subject.trim() && !change.isPending) change.mutate(draft, { onSuccess: () => setDraft(null) });
    };
    return (
      <form onSubmit={submit} className="space-y-5 rounded-lg p-4 ring-1 ring-line">
        <RecipientPicker people={contacts.people} value={draft.to} onChange={(to) => setDraft({ ...draft, to })} />
        <Field id={`${field}-subject`} label="Subject">
          <Input
            id={`${field}-subject`}
            value={draft.subject}
            maxLength={200}
            onChange={({ target }) => setDraft({ ...draft, subject: target.value })}
          />
        </Field>
        <div className="flex flex-wrap items-center gap-2">
          <Button type="submit" size="sm" disabled={!draft.subject.trim() || change.isPending}>
            {change.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
            Save
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setDraft(null)}>
            Cancel
          </Button>
        </div>
        <Problem error={change.error} />
      </form>
    );
  }
  const about = email.to ? aboutPerson(email.to) : "";
  return (
    <div className="flex flex-col items-start justify-between gap-x-4 gap-y-1 rounded-lg bg-surface/60 px-4 py-3 ring-1 ring-line sm:flex-row">
      <dl className="grid min-w-0 grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1 text-sm leading-6 [overflow-wrap:anywhere]">
        <dt className="text-fg-muted">To</dt>
        <dd className="text-fg">
          {email.to ? calledOf(email.to) : <span className="text-fg-muted">Nobody yet</span>}
          {about ? <span className="text-fg-muted">, {about}</span> : null}
        </dd>
        <dt className="text-fg-muted">Subject</dt>
        <dd className="text-fg">{email.subject}</dd>
      </dl>
      <Button
        size="sm"
        variant="ghost"
        className="-ml-3 shrink-0 sm:-mr-2 sm:-mt-1 sm:ml-0"
        aria-label="Change who it goes to and the subject"
        onClick={() => setDraft({ to: email.to, subject: email.subject })}
      >
        <Pencil aria-hidden="true" />
        Change
      </Button>
    </div>
  );
}

/** The files that go with an application by email, to save and then to attach. */
function Attach({ applicationId }: { applicationId: string }) {
  const { data: pack } = usePack(applicationId);
  const download = useDownloadPack(applicationId);
  const files = pack?.parts.filter(({ chosen, ready }) => chosen && ready) ?? [];
  if (!files.length) return null;
  const saving = download.isPending ? download.variables.only : null;
  return (
    <div className="space-y-2 rounded-lg p-4 text-sm ring-1 ring-line">
      <p className="text-fg">
        Save these and attach them. What goes along, you choose under{" "}
        <button
          type="button"
          onClick={() => goToCard("pack")}
          className="font-medium text-accent-text underline-offset-4 hover:underline"
        >
          What to send
        </button>
        .
      </p>
      <ul className="space-y-1">
        {files.map(({ key, name }) => (
          <li key={key}>
            <button
              type="button"
              disabled={download.isPending}
              onClick={() => download.mutate({ format: "pdf", only: key })}
              className="relative inline-flex items-start gap-1.5 text-left leading-6 text-fg-muted underline-offset-4 [overflow-wrap:anywhere] hover:text-fg hover:underline"
            >
              {saving === key ? (
                <LoaderCircle className="mt-1 size-3.5 shrink-0 animate-spin" aria-hidden="true" />
              ) : (
                <Download className="mt-1 size-3.5 shrink-0" aria-hidden="true" />
              )}
              <span>
                <span className="sr-only">Download </span>
                {name}
              </span>
            </button>
          </li>
        ))}
      </ul>
      <Problem error={download.error} />
    </div>
  );
}

/** One that's gone out. It stays the way it was. */
function Sent({ applicationId, text, email }: { applicationId: string; text: WrittenText; email: EmailHead }) {
  const sent = useSentEmail(applicationId, text.id);
  const { remove } = useText(applicationId, text.id);
  const busy = sent.isPending || remove.isPending;
  const to = email.to ? `To ${calledOf(email.to)}, ` : "Sent ";
  return (
    <div className="space-y-3">
      <div className="space-y-1">
        <h3 className="flex items-start gap-1.5 font-medium leading-snug text-fg">
          <CircleCheck className="mt-0.5 size-4 shrink-0 text-success" aria-hidden="true" />
          {kindOf(email.purpose).label}
        </h3>
        <p className="text-sm text-fg-muted [overflow-wrap:anywhere]">
          {to}
          {momentLabel(email.sent_at!).replace("Today", "today").replace("Yesterday", "yesterday")}.
        </p>
      </div>
      <Fold label="What you wrote" className="text-sm">
        <div className="space-y-3">
          <p className="font-medium text-fg [overflow-wrap:anywhere]">{email.subject}</p>
          <p lang={text.language} className="whitespace-pre-line leading-relaxed text-fg [overflow-wrap:anywhere]">
            {text.body}
          </p>
          <div className="flex flex-wrap gap-2">
            <CopyButton text={text.body} />
            <Button size="sm" variant="ghost" disabled={busy} onClick={() => sent.mutate(false)}>
              <Undo2 aria-hidden="true" />
              It wasn&apos;t sent
            </Button>
            <Button size="sm" variant="ghost" disabled={busy} onClick={() => remove.mutate()}>
              <Trash2 aria-hidden="true" />
              Delete
            </Button>
          </div>
          <Problem error={sent.error ?? remove.error} />
        </div>
      </Fold>
    </div>
  );
}

/** An email to an employer: who it goes to, the text with its marks, and the way out. */
export function EmailView({
  application,
  text,
  texts,
  contacts,
}: {
  application: ApplicationDetail;
  text: WrittenText;
  texts: WrittenTexts;
  contacts: Contacts;
}) {
  const inDemo = useInDemo();
  const write = useWriteAnswer(application.id);
  const sent = useSentEmail(application.id, text.id);
  const [opened, setOpened] = useState(false);
  const email = text.email!;
  const title = <h3 className="font-medium leading-snug text-fg">{kindOf(email.purpose).label}</h3>;
  const again = () => write.mutate({ id: text.id, own_words: text.own_words });
  const canDraft = email.for_a_model && !inDemo && texts.can_write && texts.emails_left > 0;

  if (email.sent_at) return <Sent applicationId={application.id} text={text} email={email} />;
  if (text.status === "writing") return <BeingWritten text={text} title={title} />;
  return (
    <div className="space-y-4">
      <TextView
        applicationId={application.id}
        text={text}
        title={title}
        head={<Head applicationId={application.id} text={text} email={email} contacts={contacts} />}
        onNew={canDraft ? again : undefined}
      >
        <div className="space-y-4">
          {email.purpose === "application" ? <Attach applicationId={application.id} /> : null}
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <OpenMail
                email={email}
                body={text.body}
                disabled={text.in_doubt > 0}
                onOpen={() => setOpened(true)}
              />
              <CopyButton text={text.body} />
              <Button
                size="sm"
                variant={opened ? "secondary" : "ghost"}
                disabled={text.in_doubt > 0 || sent.isPending}
                onClick={() => sent.mutate(true)}
              >
                {sent.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <Send aria-hidden="true" />}
                I&apos;ve sent it
              </Button>
            </div>
            <p className="text-sm text-fg-muted">
              {text.in_doubt
                ? "First settle what's underlined."
                : opened
                  ? "Once it's on its way, press \u201cI've sent it\u201d. We'll note it down and plan a day to look for an answer."
                  : "You send it yourself, from your own address. Landswell never does."}
            </p>
            <Problem error={sent.error} />
          </div>
        </div>
      </TextView>
      <WritingProblem text={text} pending={write.isPending} onRetry={again} />
      <Problem error={write.error} />
    </div>
  );
}
