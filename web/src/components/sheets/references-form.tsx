"use client";

import { Plus } from "lucide-react";
import { useId, useRef, useState } from "react";

import { EntryMenu } from "@/components/profile/item-entry";
import { Button } from "@/components/ui/button";
import { describedBy, Field, Input, Textarea } from "@/components/ui/field";
import { useFocusSoon } from "@/components/ui/use-focus-soon";
import type { Referee, SheetPage } from "@/lib/api/client";
import { MOST_PEOPLE, newPerson, wrongWith, type Wrong } from "@/lib/sheets";

import { SheetDesk } from "./sheet-desk";
import { useRows } from "./use-rows";

type People = { kind: "references"; people: Referee[] };

function Person({
  person,
  wrong,
  onChange,
}: {
  person: Referee;
  wrong: Wrong;
  onChange: (now: Partial<Referee>) => void;
}) {
  const id = useId();
  const knowsHint = "Employers ask about this first.";
  const field = (
    name: "name" | "role" | "company" | "email" | "phone",
    label: string,
    placeholder: string,
    more: { type?: string; maxLength: number },
  ) => {
    const error = name === "role" || name === "company" ? undefined : wrong[name];
    return (
      <Field id={`${id}-${name}`} label={label} error={error} optional={name !== "name"}>
        <Input
          id={`${id}-${name}`}
          value={person[name] ?? ""}
          placeholder={placeholder}
          autoComplete="off"
          onChange={(event) => onChange({ [name]: event.target.value })}
          {...more}
          {...describedBy(`${id}-${name}`, { error })}
        />
      </Field>
    );
  };
  return (
    <div className="space-y-4">
      {field("name", "Name", "Anna Korhonen", { maxLength: 120 })}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        {field("role", "What they do", "Engineering manager", { maxLength: 200 })}
        {field("company", "Where", "Example Oy", { maxLength: 200 })}
      </div>
      <Field id={`${id}-knows`} label="How you know each other" hint={knowsHint} optional>
        <Textarea
          id={`${id}-knows`}
          value={person.knows}
          maxLength={300}
          placeholder="She led the team I worked in from 2022 to 2025."
          onChange={(event) => onChange({ knows: event.target.value })}
          className="min-h-16! field-sizing-content"
          {...describedBy(`${id}-knows`, { hint: knowsHint })}
        />
      </Field>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        {field("email", "Email", "name@example.com", { type: "email", maxLength: 200 })}
        {field("phone", "Phone", "+358 40 123 4567", { type: "tel", maxLength: 40 })}
      </div>
      <label className="flex cursor-pointer items-start gap-3 text-sm leading-relaxed text-fg">
        <input
          type="checkbox"
          checked={person.agreed}
          onChange={(event) => onChange({ agreed: event.target.checked })}
          className="mt-1 size-4 shrink-0 accent-accent-fill"
        />
        <span>
          They said yes to being on this list.{" "}
          <span className="text-fg-muted">That isn&apos;t on paper. We remind you until they have.</span>
        </span>
      </label>
    </div>
  );
}

/** Who can speak for them. No model sees any of it. */
export function ReferencesForm({ sheet, people }: { sheet: SheetPage; people: Referee[] }) {
  const list = useRef<HTMLDivElement>(null);
  const focusSoon = useFocusSoon(list);
  const { rows, values, change, add, move, remove, startOver } = useRows(people);
  const [tried, setTried] = useState(false);
  const wrong = values.map(wrongWith);

  return (
    <SheetDesk<People>
      sheet={sheet}
      title="Who can speak for you"
      description="Two are enough for most employers: someone you reported to, and someone you worked beside. Ask them first, and tell them when a call may come. No language model reads this list."
      usual="References"
      content={{ kind: "references", people: values.map(tidied) }}
      isRight={wrong.every((each) => !Object.keys(each).length)}
      onWrong={() => {
        setTried(true);
        focusSoon("[aria-invalid=true]");
      }}
      onDiscard={(last) => {
        setTried(false);
        startOver(last.people);
      }}
    >
      <div ref={list} className="space-y-6">
        {rows.length ? (
          <ol aria-label="People" className="divide-y divide-line border-y border-line">
            {rows.map(({ id, value }, index) => (
              <li key={id} data-row={id} className="space-y-4 py-6">
                <div className="flex items-center justify-between gap-4">
                  <h3 className="min-w-0 font-medium text-fg [overflow-wrap:anywhere]">
                    {value.name.trim() || `Person ${index + 1}`}
                  </h3>
                  <EntryMenu
                    name={value.name.trim() || `person ${index + 1}`}
                    isFirst={index === 0}
                    isLast={index === rows.length - 1}
                    onMove={(step) => move(id, step)}
                    onRemove={() => {
                      remove(id);
                      focusSoon("[data-add]");
                    }}
                  />
                </div>
                <Person person={value} wrong={tried ? wrong[index] : {}} onChange={(now) => change(id, now)} />
              </li>
            ))}
          </ol>
        ) : null}
        {rows.length < MOST_PEOPLE ? (
          <Button
            data-add
            size="sm"
            variant="secondary"
            onClick={() => focusSoon(`[data-row="${add(newPerson())}"] input`)}
          >
            <Plus aria-hidden="true" />
            {rows.length ? "Add another person" : "Add a person"}
          </Button>
        ) : null}
      </div>
    </SheetDesk>
  );
}

/** Nothing instead of an empty field. */
const tidied = (person: Referee): Referee => ({
  ...person,
  name: person.name.trim(),
  role: person.role?.trim() || null,
  company: person.company?.trim() || null,
  email: person.email?.trim() || null,
  phone: person.phone?.trim() || null,
});
