"use client";

import { Plus } from "lucide-react";
import { useId, useState } from "react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import type { ApplicationDetail, WrittenText, WrittenTexts } from "@/lib/api/client";
import { useAnswering, useJobForm } from "@/lib/api/forms";
import { useTexts, useWriteAnswer } from "@/lib/api/texts";
import { canBeWritten } from "@/lib/forms";

import { AnswerAll } from "./answer-all";
import { AnswerStart } from "./answer-start";
import { BeingWritten, WritingProblem } from "./being-written";
import { ByHandNote } from "./form-questions";
import { QuestionForm } from "./question-form";
import { TheirForm } from "./their-form";
import { TextView } from "./text-view";

function Answer({
  applicationId,
  text,
  texts,
  byHand,
  waits,
}: {
  applicationId: string;
  text: WrittenText;
  texts: WrittenTexts;
  /** Their form wants the person's own words. */
  byHand: boolean;
  /** Others get their answers first. */
  waits: boolean;
}) {
  const titleId = useId();
  const write = useWriteAnswer(applicationId);
  const inDemo = useInDemo();
  const [again, setAgain] = useState(false);
  const title = (
    <h3 id={titleId} className="font-medium leading-snug text-fg [overflow-wrap:anywhere]">
      {text.question}
    </h3>
  );
  const start = (
    <AnswerStart
      // A question back, or an answer they switched to, brings its own words along.
      key={`${text.asks}-${text.updated_at}`}
      applicationId={applicationId}
      text={text}
      texts={texts}
      byHand={byHand}
      write={write}
      onStarted={() => setAgain(false)}
      onCancel={text.body ? () => setAgain(false) : undefined}
    />
  );
  const problem = (
    <WritingProblem
      text={text}
      pending={write.isPending}
      onRetry={() => write.mutate({ id: text.id, own_words: write.variables?.own_words ?? text.own_words })}
    />
  );

  return (
    <li aria-labelledby={titleId} className="space-y-4 py-6 first:pt-0">
      {text.status === "writing" ? (
        <BeingWritten text={text} title={title} recorded={inDemo} />
      ) : text.body ? (
        <>
          <TextView
            applicationId={applicationId}
            text={text}
            title={title}
            onNew={text.only_you || byHand ? undefined : () => setAgain(true)}
          />
          {problem}
          {again || text.asks ? <div className="rounded-lg p-4 ring-1 ring-line">{start}</div> : null}
        </>
      ) : waits ? (
        <div className="space-y-1">
          {title}
          <p className="text-sm text-fg-muted">This one waits for its turn.</p>
        </div>
      ) : (
        <>
          {title}
          {problem}
          {start}
        </>
      )}
    </li>
  );
}

function Answers({ application, texts }: { application: ApplicationDetail; texts: WrittenTexts }) {
  const write = useWriteAnswer(application.id);
  // Once it's sent, there's rarely another question to answer.
  const sent = application.stage !== "saved";
  const [adding, setAdding] = useState(false);
  const { data } = useJobForm(application.id, !sent);
  const found = sent ? undefined : data;
  const { ids } = useAnswering(application.id);
  const { answers } = texts;
  // What most people came for is there without typing.
  const atHand = sent || Boolean(found?.form);
  const byHand = found?.form?.by_hand;
  return (
    <>
      {byHand ? (
        <div className="mb-6">
          <ByHandNote said={byHand} />
        </div>
      ) : (
        <AnswerAll applicationId={application.id} texts={texts} />
      )}
      {answers.length ? (
        <ul className="mb-6 divide-y divide-line border-b border-line">
          {answers.map((text) => (
            <Answer
              key={text.id}
              applicationId={application.id}
              text={text}
              texts={texts}
              byHand={Boolean(byHand)}
              waits={ids.includes(text.id) && canBeWritten(text)}
            />
          ))}
        </ul>
      ) : null}
      {found ? <TheirForm application={application} found={found} texts={texts} /> : null}
      {atHand && !adding ? (
        <Button size="sm" variant="secondary" onClick={() => setAdding(true)}>
          <Plus aria-hidden="true" />
          {sent ? "Add a question" : "Add another question"}
        </Button>
      ) : (
        // Their form can take a moment to get here, and mustn't put away what somebody is typing.
        <div onFocus={() => setAdding(true)}>
          <QuestionForm
            applicationId={application.id}
            texts={texts}
            write={write}
            onCancel={atHand ? () => setAdding(false) : undefined}
          />
        </div>
      )}
    </>
  );
}

/** Questions from the application form, each with an answer that fits its box. */
export function AnswersCard({ application }: { application: ApplicationDetail }) {
  const titleId = useId();
  // The letter's card says so when they can't be loaded.
  const { data: texts } = useTexts(application.id);
  if (!texts) return null;
  return (
    <Card id="answers" aria-labelledby={titleId} className="scroll-mt-24">
      <CardHeader
        id={titleId}
        title="Questions in the form"
        description="Many forms ask for more than a letter. Bring one question or the whole form, and copy the answers back once you like them."
      />
      <Answers application={application} texts={texts} />
    </Card>
  );
}
