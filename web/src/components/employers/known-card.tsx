"use client";

import { LoaderCircle, RotateCw, Search } from "lucide-react";
import { useId } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Fold } from "@/components/ui/fold";
import { Problem } from "@/components/ui/problem";
import { nextDay, timeLabel } from "@/lib/agent";
import type { KnownEmployer } from "@/lib/api/client";
import { useReadUp } from "@/lib/api/employers";
import { dayPhrase, KNOWN_IN_DEMO, notesOf } from "@/lib/known-employers";

import { EmployerLink } from "./employer-link";
import { Notes } from "./notes";
import { ReadingSteps } from "./reading-steps";

/** Nobody reads up on anyone in the demo, where most employers are made up. */
function InDemo({ known }: { known: KnownEmployer }) {
  const agent =
    "With an account, an agent reads the employer's own site, the Finnish business register, Wikipedia and a web search, and writes down what helps with an application.";
  if (known.key === KNOWN_IN_DEMO.key) {
    return (
      <p className="text-sm leading-relaxed text-fg-muted">
        {known.name} is made up, and so are these notes. {agent}
      </p>
    );
  }
  return (
    <p className="text-sm leading-relaxed text-fg-muted">
      The demo asks no models, so nobody reads up on employers here. {agent}{" "}
      <EmployerLink
        employerKey={KNOWN_IN_DEMO.key}
        className="font-medium text-accent-text underline-offset-4 hover:underline"
      >
        {KNOWN_IN_DEMO.name}
      </EmployerLink>{" "}
      shows what that looks like.
    </p>
  );
}

/** The notes on an employer, and the agent that writes them. */
export function KnownCard({ known, inDemo }: { known: KnownEmployer; inDemo: boolean }) {
  const titleId = useId();
  const readUp = useReadUp(known.key);
  const notes = notesOf(known);
  const { steps, being_read: isBeingRead, read_at: readAt, readings_left: left, problem } = known;
  const reading = isBeingRead || readUp.isPending;
  const canRead = !inDemo && !reading;

  const button = (again: boolean) => (
    <Button
      size={again ? "sm" : "md"}
      variant={again ? "secondary" : "primary"}
      disabled={!left}
      onClick={() => readUp.mutate()}
      className="shrink-0"
    >
      {again ? <RotateCw aria-hidden="true" /> : <Search aria-hidden="true" />}
      {again ? "Read up again" : "Read up on them"}
    </Button>
  );

  return (
    <Card id="known" aria-labelledby={titleId} className="scroll-mt-24">
      <CardHeader
        id={titleId}
        title="What's known about them"
        description={
          notes.length
            ? "Short notes, each with its source. Letters, answers and interview questions build on them, so cross out what's wrong."
            : undefined
        }
        action={notes.length && canRead ? button(true) : undefined}
        stacks
      />
      <div className="space-y-6">
        {reading ? (
          <div className="space-y-4">
            <p role="status" className="flex items-center gap-2 text-sm text-fg-muted">
              <LoaderCircle className="size-4 shrink-0 animate-spin" aria-hidden="true" />
              An agent is reading up on them. It takes about a minute, and you can leave this page.
            </p>
            {steps.length ? <ReadingSteps steps={steps} /> : null}
          </div>
        ) : null}
        {notes.length ? <Notes known={known} /> : null}
        {inDemo ? <InDemo known={known} /> : null}
        {notes.length || reading || inDemo ? null : (
          <div className="space-y-4">
            <p className="text-sm leading-relaxed text-fg-muted">
              {readAt
                ? `An agent read up on them ${dayPhrase(readAt)} and found nothing that helps with an application. You can add what you know, or a page that it missed.`
                : "Nothing yet, apart from their ads. An agent can read their own site, the Finnish business register, Wikipedia and a web search, five pages at most, and write down what helps with an application."}
            </p>
            {button(Boolean(readAt))}
          </div>
        )}
        {problem && !reading ? <p className="text-sm text-warning">{problem}</p> : null}
        <Problem error={readUp.error} />
        {!left && !inDemo && !reading ? (
          <p className="text-xs text-fg-muted">
            That&apos;s all the reading up for today. There&apos;s more at {timeLabel(nextDay())}.
          </p>
        ) : null}
        {steps.length && !reading ? (
          <Fold label={readAt ? `How it was found, ${dayPhrase(readAt)}` : "What happened"} className="text-sm">
            <ReadingSteps steps={steps} />
          </Fold>
        ) : null}
      </div>
    </Card>
  );
}
