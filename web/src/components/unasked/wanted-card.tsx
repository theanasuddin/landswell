"use client";

import { useId } from "react";

import { SkillChips } from "@/components/jobs/skill-chips";
import { useAddingSkills } from "@/components/profile/use-adding-skills";
import { Card, CardHeader } from "@/components/ui/card";
import type { ApplicationDetail } from "@/lib/api/client";
import { whoSays } from "@/lib/unasked";

/** What the CV and the letter go by, where no ad says what's asked for. */
export function WantedCard({ unasked }: { unasked: NonNullable<ApplicationDetail["unasked"]> }) {
  const titleId = useId();
  const adding = useAddingSkills();
  const { by, must, nice } = unasked;
  return (
    <Card aria-labelledby={titleId}>
      <CardHeader id={titleId} title="What jobs like this ask for" />
      <div className="space-y-4 text-sm leading-relaxed">
        {by === null ? (
          <p className="text-fg-muted">
            Too few jobs of this kind are open here to tell. Your CV and your letter go by what you&apos;ve done most
            lately.
          </p>
        ) : (
          <>
            {must.length ? <SkillChips skills={must} label="Skills that most of them ask for" adding={adding} /> : null}
            {nice.length ? (
              <div className="space-y-1.5">
                <p className="text-xs text-fg-muted">Now and then:</p>
                <SkillChips skills={nice} label="Skills that some of them ask for" adding={adding} />
              </div>
            ) : null}
            <p className="text-fg-muted">{whoSays(unasked)}</p>
            {[...must, ...nice].some(({ have }) => !have) ? (
              <p className="text-fg-muted">Know one that isn&apos;t on your profile? Press it to add it.</p>
            ) : null}
            {adding.says}
          </>
        )}
      </div>
    </Card>
  );
}
