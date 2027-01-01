"use client";

import { Plus } from "lucide-react";

import type { AddingSkills } from "@/components/profile/use-adding-skills";
import { Chip, chipClasses } from "@/components/ui/chip";
import type { JobSkill } from "@/lib/api/client";
import { cn } from "@/lib/cn";

import { SkillName } from "./job-card";

/** Skills that are asked for. Those that aren't on the profile can be added with one press. */
export function SkillChips({
  skills,
  label,
  adding,
}: {
  skills: JobSkill[];
  label: string;
  /** Left out where the profile doesn't come into it. */
  adding?: AddingSkills;
}) {
  return (
    <ul className="flex flex-wrap gap-1.5" aria-label={label}>
      {skills.map((skill) => (
        <li key={skill.slug} className="flex">
          {adding && !skill.have ? (
            <button
              type="button"
              disabled={adding.busy}
              onClick={() => adding.add([skill.name])}
              title="Add it to your profile"
              aria-label={`Add ${skill.name} to your profile`}
              className={cn(chipClasses(), "transition-colors hover:bg-line hover:text-fg")}
            >
              <Plus className="size-3 shrink-0" aria-hidden="true" />
              {skill.name}
            </button>
          ) : (
            <Chip>
              <SkillName skill={skill} />
            </Chip>
          )}
        </li>
      ))}
    </ul>
  );
}
