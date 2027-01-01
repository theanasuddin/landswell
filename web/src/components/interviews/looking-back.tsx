"use client";

import { Mail } from "lucide-react";
import { useId } from "react";

import { ButtonLink } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import type { ApplicationDetail, Interview, Preparation } from "@/lib/api/client";
import { pastPhrase } from "@/lib/applications";

import { AddQuestion } from "./add-question";

/** Right after an interview: what they asked, a word of thanks, and what comes next. */
export function LookingBack({
  application,
  interview,
  preparation,
}: {
  application: ApplicationDetail;
  interview: Interview;
  preparation: Preparation;
}) {
  const titleId = useId();
  const asked = preparation.questions.filter((question) => question.asked);
  return (
    <Card aria-labelledby={titleId} className="space-y-5">
      <CardHeader
        id={titleId}
        title="How did it go?"
        description={`${interview.name}, ${pastPhrase(interview.on)}. Write down what they asked while you still know it. It helps with the next round, and with the next employer.`}
        alone
      />
      {asked.length ? (
        <ul className="list-disc space-y-1.5 pl-4 text-sm leading-relaxed text-fg marker:text-fg-muted" aria-label="What they asked">
          {asked.map((question) => (
            <li key={question.id} className="[overflow-wrap:anywhere]">
              {question.question}
            </li>
          ))}
        </ul>
      ) : null}
      <AddQuestion
        applicationId={application.id}
        label="They asked"
        like="One question at a time"
        what={{ asked: true }}
      />
      <div className="flex flex-wrap gap-2 border-t border-line pt-5">
        <ButtonLink size="sm" variant="secondary" href={`/applications/${application.id}?email=thanks#emails`}>
          <Mail aria-hidden="true" />
          Write a thank-you
        </ButtonLink>
        <ButtonLink size="sm" variant="ghost" href={`/applications/${application.id}#next-step`}>
          Plan what comes next
        </ButtonLink>
      </div>
    </Card>
  );
}
