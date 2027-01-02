"use client";

import { Check, ChevronRight, CircleCheck, ListChecks, LoaderCircle, Play, RotateCw } from "lucide-react";
import Link from "next/link";
import { useId, useState, type ReactNode } from "react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { WritingProblem } from "@/components/letters/being-written";
import { WritingSteps } from "@/components/letters/writing-steps";
import { ModelButton } from "@/components/models/model-button";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Problem } from "@/components/ui/problem";
import { PulseDot } from "@/components/ui/pulse-dot";
import { useWithoutAnAd } from "@/components/unasked/without-an-ad";
import { nextDay, timeLabel } from "@/lib/agent";
import type { CvForJob } from "@/lib/api/client";
import { useAcceptAllChanges, useStartCvOver, useSuggestCv } from "@/lib/api/cvs";
import { messageOf } from "@/lib/api/errors";
import { changesLabel, suggestionsLabel, sureOnes, wasLookedAt } from "@/lib/cv";

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";

/** What there is to say about the CV as a whole, before anyone reads it. */
function whereItStands(cv: CvForJob): { title: ReactNode; text: string } {
  const { open, accepted, changes, problem } = cv;
  if (open) {
    const asking = open - sureOnes(cv);
    const more = asking
      ? `${asking === 1 ? "One of them asks" : `${asking} of them ask`} you something that only you can know.`
      : problem
        ? "New wordings are still to come."
        : "Your profile stays as it is.";
    return { title: suggestionsLabel(open), text: `Each one stands in its place on the CV below. ${more}` };
  }
  if (accepted) {
    return {
      title: (
        <span className="flex items-start gap-2">
          <CircleCheck className="mt-0.5 size-5 shrink-0 text-success" aria-hidden="true" />
          Ready, with {changesLabel(accepted)}
        </span>
      ),
      text: "The file has what you see below. You can still change any line of it.",
    };
  }
  if (changes.length) return { title: "Nothing changed", text: "You kept everything the way it was." };
  if (problem) {
    return { title: "No suggestions yet", text: "The order of things is fine as it is. New wordings are still to come." };
  }
  return { title: "Nothing to change", text: "What this job asks for comes first already." };
}

/** What the demo says about its recording, which is for the CV of one job. */
function InDemo({ applicationId, recorded }: { applicationId: string; recorded: CvForJob["recorded"] }) {
  if (recorded?.application_id === applicationId) {
    return "The demo asks no models, so this is a recording. One of them went through Mira\u2019s CV with this ad beside it, and you\u2019ll see every step.";
  }
  if (!recorded) return "The demo asks no models, but you can change any line of this CV yourself.";
  return (
    <>
      The demo asks no models. You can change any line of this CV yourself, or{" "}
      <Link href={`/applications/${recorded.application_id}/cv`} className={linkClasses}>
        watch how one went through the CV for {recorded.company}
      </Link>
      .
    </>
  );
}

/** Looking for what to change on the CV, how it went, and what's still to decide. */
export function SuggestionsCard({
  applicationId,
  cv,
  onShowFirst,
}: {
  applicationId: string;
  cv: CvForJob;
  /** Go to the first suggestion on the CV. */
  onShowFirst: () => void;
}) {
  const titleId = useId();
  const withoutAnAd = useWithoutAnAd();
  const suggest = useSuggestCv(applicationId);
  const acceptAll = useAcceptAllChanges(applicationId);
  const startOver = useStartCvOver(applicationId);
  const [asking, setAsking] = useState(false);
  const { status, open, changes, steps, left, a_day: aDay } = cv;
  const looked = wasLookedAt(cv);
  const sure = sureOnes(cv);
  const inDemo = useInDemo();
  const toWatch = inDemo && cv.recorded?.application_id === applicationId;

  const heading = (title: ReactNode, text: ReactNode) => (
    <header className="space-y-1">
      {/* Read out when it changes: "2 suggestions to look at". */}
      <h2 id={titleId} aria-live="polite" className="text-lg font-semibold leading-tight text-fg">
        {title}
      </h2>
      <p className="text-sm leading-relaxed text-fg-muted">{text}</p>
    </header>
  );
  const look = inDemo && !toWatch ? null : (
    <Button
      size={looked ? "sm" : "md"}
      variant={toWatch && looked ? "secondary" : looked ? "ghost" : "primary"}
      disabled={!left || suggest.isPending}
      onClick={() => suggest.mutate()}
    >
      {suggest.isPending ? (
        <LoaderCircle className="animate-spin" aria-hidden="true" />
      ) : toWatch ? (
        <Play aria-hidden="true" />
      ) : looked ? (
        <RotateCw aria-hidden="true" />
      ) : (
        <ListChecks aria-hidden="true" />
      )}
      {toWatch ? "Watch a model look at it" : looked ? "Look again" : "Suggest changes"}
    </Button>
  );
  const used = `You've had today's ${aDay} looks at a CV. You get ${aDay} more at ${timeLabel(nextDay())}.`;

  if (status === "writing") {
    return (
      <Card aria-labelledby={titleId} className="space-y-6">
        {heading(
          "Looking for what to change",
          <span className="flex items-start gap-2">
            <PulseDot className="relative mt-1.5 size-2" />
            {inDemo
              ? "A recording of a real model at work. Here it\u2019s a little slower, so you can follow."
              : "You can leave this page, and the suggestions will be here when you\u2019re back."}
          </span>,
        )}
        <WritingSteps steps={steps} />
      </Card>
    );
  }

  if (!cv.can_write) {
    return (
      <Card aria-labelledby={titleId}>
        {heading(
          "There's not much to go by yet",
          <>
            Your profile has no work, studies or projects.{" "}
            <Link href="/documents" className={linkClasses}>
              Upload your CV
            </Link>{" "}
            or{" "}
            <Link href="/profile" className={linkClasses}>
              add them yourself
            </Link>
            .
          </>,
        )}
      </Card>
    );
  }

  if (!looked) {
    return (
      <Card aria-labelledby={titleId} className="space-y-4">
        {heading(
          "Get it ready for this job",
          `You get suggestions for what to put first${cv.new_wordings ? ", a headline, a summary and a few clearer lines" : ""}. Nothing changes until you say so, and your profile stays as it is.`,
        )}
        {look ? (
          <div className="flex flex-wrap items-center gap-2">
            {look}
            {cv.new_wordings ? <ModelButton kind="cv" /> : null}
          </div>
        ) : null}
        <Problem error={suggest.error} />
        <p className="text-xs leading-relaxed text-fg-muted">
          {inDemo ? (
            <InDemo applicationId={applicationId} recorded={cv.recorded} />
          ) : left ? (
            <>
              {cv.new_wordings
                ? `A model reads ${withoutAnAd ? "what jobs like this ask for" : "the ad"} and your profile, without your name or your contact details. Whatever it writes is checked against your profile.`
                : "It leaves your wording alone, because new lines would come in English and your CV isn't in it."}{" "}
              {left} of {aDay} left today.
            </>
          ) : (
            used
          )}
        </p>
      </Card>
    );
  }

  const { title, text } = whereItStands(cv);
  return (
    <Card aria-labelledby={titleId} className="space-y-4">
      {heading(title, text)}
      <WritingProblem
        text={cv}
        pending={suggest.isPending}
        onRetry={() => suggest.mutate()}
        brokeOff="The last look broke off halfway."
      />
      <div className="flex flex-wrap items-center gap-2">
        {open ? (
          <>
            <Button size="sm" onClick={onShowFirst}>
              {open === 1 ? "Show me" : "Show me the first"}
            </Button>
            {sure > 1 ? (
              <Button size="sm" variant="secondary" disabled={acceptAll.isPending} onClick={() => acceptAll.mutate()}>
                {acceptAll.isPending ? (
                  <LoaderCircle className="animate-spin" aria-hidden="true" />
                ) : (
                  <Check aria-hidden="true" />
                )}
                {sure === open ? "Use all" : `Use the other ${sure}`}
              </Button>
            ) : null}
          </>
        ) : null}
        {look}
        {cv.new_wordings ? <ModelButton kind="cv" /> : null}
        {changes.length ? (
          <Button size="sm" variant="ghost" onClick={() => setAsking(true)}>
            Start over
          </Button>
        ) : null}
      </div>
      <Problem error={suggest.error ?? acceptAll.error} />
      {inDemo ? (
        <p className="text-xs leading-relaxed text-fg-muted">
          <InDemo applicationId={applicationId} recorded={cv.recorded} />
        </p>
      ) : left ? null : (
        <p className="text-xs leading-relaxed text-fg-muted">{used}</p>
      )}
      <details className="group">
        <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-sm text-fg-muted transition-colors hover:text-fg [&::-webkit-details-marker]:hidden">
          <ChevronRight className="size-4 transition-transform group-open:rotate-90" aria-hidden="true" />
          How they were found
        </summary>
        <div className="mt-4">
          <WritingSteps steps={steps} />
        </div>
      </details>
      <ConfirmDialog
        open={asking}
        onOpenChange={(next) => {
          setAsking(next);
          if (!next) startOver.reset();
        }}
        title="Start over with this CV?"
        description="It goes back to what it started from. What you accepted, skipped or wrote yourself for this job is gone."
        confirm="Start over"
        pending={startOver.isPending}
        error={messageOf(startOver.error)}
        onConfirm={() => startOver.mutate(undefined, { onSuccess: () => setAsking(false) })}
      />
    </Card>
  );
}
