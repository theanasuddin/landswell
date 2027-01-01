"use client";

import { PenLine } from "lucide-react";
import { useState } from "react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { Button } from "@/components/ui/button";
import { Problem } from "@/components/ui/problem";
import { PulseDot } from "@/components/ui/pulse-dot";
import type { WrittenTexts } from "@/lib/api/client";
import { stopAnswering, useAnswerAll, useAnswering } from "@/lib/api/forms";
import { canBeWritten } from "@/lib/forms";

/** How far it is with several questions, and a way to go on with the ones that are left. */
export function AnswerAll({ applicationId, texts }: { applicationId: string; texts: WrittenTexts }) {
  const { ids: answering, error } = useAnswering(applicationId);
  const answerAll = useAnswerAll(applicationId);
  const inDemo = useInDemo();
  const [stopping, setStopping] = useState(false);
  const { answers, answers_left: left, can_write: canWrite } = texts;
  const ready = answers.filter(canBeWritten);

  if (answering.length) {
    const at = answers.filter((text) => answering.includes(text.id) && !canBeWritten(text)).length;
    return (
      <div role="status" className="mb-6 flex flex-wrap items-center justify-between gap-x-6 gap-y-3 rounded-lg bg-surface px-4 py-3 text-sm text-fg ring-1 ring-line">
        <p className="flex min-w-0 flex-1 basis-60 items-start gap-2">
          <PulseDot className="relative mt-1.5 size-2" />
          {stopping
            ? "This one still gets finished."
            : `Answering question ${Math.max(at, 1)} of ${answering.length}. You can look around in the app meanwhile.`}
        </p>
        {stopping || answering.length < 2 ? null : (
          <Button
            size="sm"
            variant="secondary"
            onClick={() => {
              setStopping(true);
              stopAnswering(applicationId);
            }}
          >
            Stop after this one
          </Button>
        )}
      </div>
    );
  }
  // One question has its own button, and one that's being written says so itself.
  if (ready.length < 2 || !canWrite || !left || inDemo || answers.some(({ status }) => status === "writing")) return null;
  return (
    <div className="mb-6 space-y-3">
      <Button
        size="sm"
        variant="secondary"
        onClick={() => {
          setStopping(false);
          answerAll.mutate(ready.slice(0, left).map(({ id }) => id));
        }}
      >
        <PenLine aria-hidden="true" />
        Answer the {Math.min(ready.length, left)} that are left
      </Button>
      <Problem error={error} />
    </div>
  );
}
