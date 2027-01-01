"use client";

import { LoaderCircle, PenLine, Plus } from "lucide-react";
import { useId, useState, type FormEvent } from "react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { Button } from "@/components/ui/button";
import { SingleChoiceChips } from "@/components/ui/choice-chips";
import { Field, Textarea } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useWithoutAnAd } from "@/components/unasked/without-an-ad";
import { nextDay, timeLabel } from "@/lib/agent";
import type { Contact, Contacts, EmailPurpose, WrittenText, WrittenTexts } from "@/lib/api/client";
import { useBeginEmail } from "@/lib/api/outreach";
import type { WriteAnswer } from "@/lib/api/texts";
import { kindOf } from "@/lib/outreach";

import { RecipientPicker } from "./recipient-picker";

const LONGEST = 2_000;

/** A new email: what it's for, to whom it goes, and what they'd like to say. */
export function EmailStart({
  applicationId,
  contacts,
  texts,
  write,
  first,
  onDone,
  onCancel,
}: {
  applicationId: string;
  contacts: Contacts;
  texts: WrittenTexts;
  write: WriteAnswer;
  /** What they've picked already. */
  first: EmailPurpose | null;
  onDone: (email: WrittenText) => void;
  onCancel: () => void;
}) {
  const id = useId();
  const inDemo = useInDemo();
  const begin = useBeginEmail(applicationId);
  const offered = contacts.offers;
  const [purpose, setPurpose] = useState<EmailPurpose>(
    () => offered.find((offer) => offer.purpose === first)?.purpose ?? offered[0].purpose,
  );
  const offer = offered.find((each) => each.purpose === purpose) ?? offered[0];
  // Until they choose someone, it's whoever goes with this kind of email.
  const [chosen, setChosen] = useState<{ to: Contact | null } | null>(null);
  const to = chosen ? chosen.to : offer.to;
  const [agrees, setAgrees] = useState(true);
  const [said, setSaid] = useState("");
  const kind = kindOf(purpose);
  const isInvitation = purpose === "invitation";
  const words = isInvitation
    ? agrees
      ? { label: "Anything to add?", like: "Is there something I should prepare?" }
      : { label: "When could you make it?", like: "on Wednesday after 12" }
    : kind.words;
  const typed = said.trim();
  const canDraft = offer.for_a_model && !inDemo && texts.can_write && texts.emails_left > 0;
  const busy = begin.isPending || write.isPending;
  const waits = Boolean(kind.words?.needed) && !typed;

  function start(byModel: boolean) {
    if (busy || waits) return;
    begin.mutate(
      { purpose, to, said: typed || null, agrees },
      {
        onSuccess: (email) => {
          if (byModel) write.mutate({ id: email.id, own_words: email.own_words });
          onDone(email);
        },
      },
    );
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    start(canDraft);
  }

  return (
    <form onSubmit={submit} className="space-y-6 rounded-lg p-4 ring-1 ring-line sm:p-5">
      <div className="space-y-2">
        <SingleChoiceChips
          name={`${id}-purpose`}
          legend="What is it for?"
          options={offered.map((each) => ({ value: each.purpose, label: kindOf(each.purpose).label }))}
          value={purpose}
          onChange={(next) => {
            if (!next) return;
            setPurpose(next);
            setAgrees(true);
          }}
        />
        {offer.why ? <p className="text-xs leading-relaxed text-fg-muted">{offer.why}</p> : null}
      </div>
      <RecipientPicker
        // Another kind of email may go to someone else.
        key={chosen ? "chosen" : purpose}
        people={contacts.people}
        value={to}
        onChange={(next) => setChosen({ to: next })}
      />
      {isInvitation ? (
        <SingleChoiceChips
          name={`${id}-agrees`}
          legend="Does the time suit you?"
          options={[
            { value: "yes", label: "Yes" },
            { value: "no", label: "No, I need another one" },
          ]}
          value={agrees ? "yes" : "no"}
          onChange={(next) => setAgrees(next === "yes")}
        />
      ) : null}
      {words ? (
        <div className="space-y-3">
          <Field id={`${id}-said`} label={words.label} optional={!kind.words?.needed}>
            <Textarea
              id={`${id}-said`}
              value={said}
              maxLength={LONGEST}
              placeholder={words.like}
              onChange={({ target }) => setSaid(target.value)}
              className="min-h-16! field-sizing-content"
            />
          </Field>
          {purpose === "question" && contacts.questions.length ? (
            <Suggested questions={contacts.questions} said={said} onAdd={setSaid} />
          ) : null}
        </div>
      ) : null}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <Button type="submit" size="sm" disabled={busy || waits}>
            {busy ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : <PenLine aria-hidden="true" />}
            Write it
          </Button>
          {canDraft ? (
            <Button size="sm" variant="secondary" disabled={busy || waits} onClick={() => start(false)}>
              Use the plain version
            </Button>
          ) : null}
          <Button size="sm" variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        </div>
        {offer.for_a_model ? (
          <p className="text-xs leading-relaxed text-fg-muted">
            {canDraft
              ? "It names the work of yours that fits best. The plain version is shorter, and there at once."
              : inDemo
                ? "The demo asks no models, so you get the plain version. With an account, it also names the work of yours that fits best."
                : texts.can_write
                  ? `You've had today's ${texts.emails_a_day} drafts, so you get the plain version. There are ${texts.emails_a_day} more at ${timeLabel(nextDay())}.`
                  : "You get the plain version. Once your profile has some work on it, it can name that too."}
          </p>
        ) : null}
        <Problem error={begin.error ?? write.error} />
      </div>
    </form>
  );
}

/** What the ad leaves open. */
function Suggested({ questions, said, onAdd }: { questions: string[]; said: string; onAdd: (said: string) => void }) {
  const withoutAnAd = useWithoutAnAd();
  const left = questions.filter((question) => !said.includes(question));
  if (!left.length) return null;
  return (
    <div className="space-y-2">
      <p className="text-xs text-fg-muted">{withoutAnAd ? "What you could ask:" : "What the ad leaves open:"}</p>
      <ul className="space-y-1.5">
        {left.map((question) => (
          <li key={question}>
            <button
              type="button"
              onClick={() => onAdd([said.trim(), question].filter(Boolean).join("\n"))}
              className="inline-flex items-start gap-1.5 text-left text-sm leading-6 text-fg-muted transition-colors hover:text-fg"
            >
              <Plus className="mt-1 size-3.5 shrink-0" aria-hidden="true" />
              <span>
                <span className="sr-only">Add: </span>
                {question}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
