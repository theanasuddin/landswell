"use client";

import { PenLine, Plus } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { LoadError } from "@/components/ui/load-error";
import { Skeleton } from "@/components/ui/skeleton";
import type { ApplicationDetail, Contacts, EmailPurpose, WrittenTexts } from "@/lib/api/client";
import { useContacts } from "@/lib/api/outreach";
import { useTexts, useWriteAnswer } from "@/lib/api/texts";
import { onThisPage } from "@/lib/go-to";
import { asPurpose, kindOf } from "@/lib/outreach";

import { EmailStart } from "./email-start";
import { EmailView } from "./email-view";

/** Emails that are worth writing now, each with its reason. */
function Offers({ contacts, onPick }: { contacts: Contacts; onPick: (purpose: EmailPurpose) => void }) {
  const offers = contacts.offers.filter(({ why }) => why);
  if (!offers.length) return null;
  return (
    <ul className="divide-y divide-line">
      {offers.map(({ purpose, why }) => (
        <li key={purpose} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 py-4 first:pt-0">
          <div className="min-w-0 flex-1 basis-60 space-y-0.5 [overflow-wrap:anywhere]">
            <h3 className="text-sm font-medium text-fg">{kindOf(purpose).label}</h3>
            <p className="text-sm leading-relaxed text-fg-muted">{why}</p>
          </div>
          <Button size="sm" variant="secondary" onClick={() => onPick(purpose)}>
            <PenLine aria-hidden="true" />
            Write it
            <span className="sr-only">: {kindOf(purpose).label}</span>
          </Button>
        </li>
      ))}
    </ul>
  );
}

function Emails({ application, texts, contacts }: { application: ApplicationDetail; texts: WrittenTexts; contacts: Contacts }) {
  // A link from Today or from an email says which one.
  const wanted = asPurpose(useSearchParams().get("email"));
  const write = useWriteAnswer(application.id);
  const { emails } = texts;
  const isDrafted = emails.some(({ email }) => email?.purpose === wanted && !email?.sent_at);
  const [picked, setPicked] = useState<{ purpose: EmailPurpose | null } | null>(null);
  const starting = wanted && !isDrafted ? { purpose: wanted } : picked;
  function close() {
    setPicked(null);
    // So that the same link works once more, and a reload doesn't begin another one.
    if (wanted) window.history.replaceState(null, "", window.location.pathname);
  }
  useEffect(() => {
    // The link may be on this very page, such as the one in the next step.
    if (wanted) onThisPage("emails")?.scrollIntoView();
  }, [wanted]);
  // The button they've pressed is gone then, so the keyboard goes on with what came of it.
  const [fresh, setFresh] = useState<string | null>(null);
  const place = useRef<HTMLLIElement>(null);
  const isThere = emails.some(({ id }) => id === fresh);
  useEffect(() => {
    if (fresh && isThere) place.current?.focus();
  }, [fresh, isThere]);

  return (
    <div className="space-y-6">
      {emails.length ? (
        <ul className="divide-y divide-line border-b border-line">
          {emails.map((text) => (
            <li
              key={text.id}
              ref={text.id === fresh ? place : undefined}
              tabIndex={-1}
              aria-label={kindOf(text.email!.purpose).label}
              className="py-6 outline-none first:pt-0"
            >
              <EmailView application={application} text={text} texts={texts} contacts={contacts} />
            </li>
          ))}
        </ul>
      ) : null}
      {starting ? (
        <EmailStart
          key={starting.purpose ?? "any"}
          applicationId={application.id}
          contacts={contacts}
          texts={texts}
          write={write}
          first={starting.purpose}
          onDone={(email) => {
            close();
            setFresh(email.id);
          }}
          onCancel={close}
        />
      ) : (
        <div className="space-y-4">
          <Offers contacts={contacts} onPick={(purpose) => setPicked({ purpose })} />
          <Button size="sm" variant="secondary" onClick={() => setPicked({ purpose: null })}>
            <Plus aria-hidden="true" />
            {emails.length || contacts.offers.some(({ why }) => why) ? "Write another email" : "Write an email"}
          </Button>
        </div>
      )}
    </div>
  );
}

/** What someone writes to the employer, from the first question to a thank-you. */
export function EmailsCard({ application }: { application: ApplicationDetail }) {
  const titleId = useId();
  // The letter's card says so when they can't be loaded.
  const { data: texts } = useTexts(application.id);
  const { data: contacts, error, refetch } = useContacts(application.id);
  if (!texts) return null;
  return (
    <Card id="emails" aria-labelledby={titleId} className="scroll-mt-24">
      <CardHeader
        id={titleId}
        title="Emails"
        description={`${
          application.unasked
            ? "The application itself, a follow-up, a thank-you."
            : "A question before you apply, a few lines to the person in the ad, a follow-up, a thank-you."
        } It opens finished in your own mail, and you send it.`}
      />
      {contacts ? (
        <Emails application={application} texts={texts} contacts={contacts} />
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : (
        <Skeleton className="h-20 rounded-lg" />
      )}
    </Card>
  );
}
