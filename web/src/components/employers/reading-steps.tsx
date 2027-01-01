import { TimelineItem, type DotKind } from "@/components/ui/timeline-item";
import type { ReadingStep } from "@/lib/api/client";

const DOTS: Record<ReadingStep["status"], DotKind> = { working: "working", done: "done", failed: "off" };

/** What an agent does to find out about an employer, one dot for each step. */
export function ReadingSteps({ steps }: { steps: ReadingStep[] }) {
  return (
    <ol aria-label="Steps" aria-live="polite" aria-relevant="additions text">
      {steps.map((step, index) => (
        // Steps are only ever added at the end.
        <TimelineItem key={index} dot={DOTS[step.status]} last={index === steps.length - 1}>
          <div className="space-y-1 text-sm leading-relaxed text-fg-muted [overflow-wrap:anywhere]">
            <p className="font-medium leading-snug text-fg">{step.title}</p>
            {step.found ? <p>{step.found}</p> : null}
            {step.made_by ? <p className="font-mono text-xs">{step.made_by}</p> : null}
          </div>
        </TimelineItem>
      ))}
    </ol>
  );
}
