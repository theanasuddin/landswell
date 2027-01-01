"use client";

import { Plus } from "lucide-react";
import Link from "next/link";
import { useId, useRef } from "react";

import { EntryMenu } from "@/components/profile/item-entry";
import { Button } from "@/components/ui/button";
import { CheckNote } from "@/components/ui/check-note";
import { Dotted } from "@/components/ui/dotted";
import { describedBy, Field, Textarea } from "@/components/ui/field";
import { TagInput } from "@/components/ui/tag-input";
import { useFocusSoon } from "@/components/ui/use-focus-soon";
import type { ChosenProject, ProjectToPick, SheetPage } from "@/lib/api/client";
import { chosen as asChosen, MOST_PROJECTS, MOST_TOOLS, onProfile } from "@/lib/sheets";

import { SheetDesk } from "./sheet-desk";
import { useRows } from "./use-rows";

type Projects = { kind: "projects"; chosen: ChosenProject[] };

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";

/** What to say about one of them here. Its name, its dates and its points are on the profile. */
function Project({
  project,
  item,
  onChange,
}: {
  project: ChosenProject;
  item: ProjectToPick;
  onChange: (now: Partial<ChosenProject>) => void;
}) {
  const id = useId();
  const aboutHint = "For someone who has never seen it. Your points stand below.";
  const { left_out: leftOut } = project;
  return (
    <div className="space-y-5">
      <Field id={`${id}-about`} label="What it is" hint={aboutHint} optional>
        <Textarea
          id={`${id}-about`}
          value={project.about}
          maxLength={1_000}
          placeholder="A map that shows where the buses are. About 200 people look at it on a rainy Monday."
          onChange={(event) => onChange({ about: event.target.value })}
          className="min-h-16! field-sizing-content"
          {...describedBy(`${id}-about`, { hint: aboutHint })}
        />
      </Field>
      {item.points.length ? (
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium text-fg">Points from your profile</legend>
          {item.points.map((point) => (
            <label key={point} className="flex cursor-pointer items-start gap-3 text-sm leading-relaxed text-fg">
              <input
                type="checkbox"
                checked={!leftOut.includes(point)}
                onChange={({ target }) =>
                  onChange({ left_out: target.checked ? leftOut.filter((each) => each !== point) : [...leftOut, point] })
                }
                className="mt-1 size-4 shrink-0 accent-accent-fill"
              />
              <span className="min-w-0 [overflow-wrap:anywhere]">{point}</span>
            </label>
          ))}
        </fieldset>
      ) : null}
      <Field id={`${id}-tools`} label="Made with" optional>
        <TagInput
          id={`${id}-tools`}
          value={project.tools}
          onChange={(tools) => onChange({ tools })}
          max={MOST_TOOLS}
          placeholder="Python, PostgreSQL"
          itemLabel="tool"
        />
      </Field>
    </div>
  );
}

/** Their best work, from the profile. A correction there is on the sheet, too. */
export function ProjectsForm({ sheet, chosen }: { sheet: SheetPage; chosen: ChosenProject[] }) {
  const list = useRef<HTMLDivElement>(null);
  const focusSoon = useFocusSoon(list);
  const { rows, values, change, add, move, remove, startOver } = useRows(chosen);
  const shown = values.map((each) => onProfile(each, sheet.to_pick)?.key);
  const others = sheet.to_pick.filter(({ key }) => !shown.includes(key));

  return (
    <SheetDesk<Projects>
      sheet={sheet}
      title="Your best work"
      description="Three that fit the job say more than ten. Names, dates and points come from your profile, so what you change there changes here."
      usual="Projects"
      content={{ kind: "projects", chosen: values }}
      onDiscard={(last) => startOver(last.chosen)}
    >
      <div ref={list} className="space-y-6">
        {rows.length ? (
          <ol aria-label="On the sheet" className="divide-y divide-line border-y border-line">
            {rows.map(({ id, value }, index) => {
              const item = onProfile(value, sheet.to_pick);
              const name = item?.name ?? value.name;
              return (
                <li key={id} data-row={id} className="space-y-4 py-6">
                  <div className="flex items-start justify-between gap-4">
                    <div className="min-w-0 space-y-1 [overflow-wrap:anywhere]">
                      <h3 className="font-medium text-fg">{name}</h3>
                      {item ? (
                        <Dotted className="text-sm text-fg-muted">
                          {item.about || null}
                          {item.when || null}
                        </Dotted>
                      ) : (
                        <CheckNote>It isn&apos;t on your profile any more, so it&apos;s not on the sheet.</CheckNote>
                      )}
                    </div>
                    <EntryMenu
                      name={name}
                      isFirst={index === 0}
                      isLast={index === rows.length - 1}
                      onMove={(step) => move(id, step)}
                      onRemove={() => {
                        remove(id);
                        focusSoon("[data-add]");
                      }}
                    />
                  </div>
                  {item ? <Project project={value} item={item} onChange={(now) => change(id, now)} /> : null}
                </li>
              );
            })}
          </ol>
        ) : null}
        {!sheet.to_pick.length ? (
          <p className="text-sm leading-relaxed text-fg-muted">
            There&apos;s nothing on your profile to put here yet.{" "}
            <Link href="/profile#project" className={linkClasses}>
              Add a project there
            </Link>
            .
          </p>
        ) : others.length && rows.length < MOST_PROJECTS ? (
          <section aria-label="Also on your profile" className="space-y-3">
            <h3 className="text-sm font-medium text-fg">
              {rows.length ? "Also on your profile" : "Pick from your profile"}
            </h3>
            <ul className="space-y-2">
              {others.map((item) => (
                <li key={item.key} className="flex items-center justify-between gap-4 text-sm">
                  <div className="min-w-0 [overflow-wrap:anywhere]">
                    <p className="text-fg">{item.name}</p>
                    <Dotted className="text-xs text-fg-muted">
                      {item.about || null}
                      {item.when || null}
                    </Dotted>
                  </div>
                  <Button
                    data-add
                    size="sm"
                    variant="ghost"
                    aria-label={`Add ${item.name}`}
                    onClick={() => focusSoon(`[data-row="${add(asChosen(item))}"] textarea`)}
                  >
                    <Plus aria-hidden="true" />
                    Add
                  </Button>
                </li>
              ))}
            </ul>
          </section>
        ) : null}
      </div>
    </SheetDesk>
  );
}
