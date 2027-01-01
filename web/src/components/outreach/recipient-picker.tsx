"use client";

import { useId, useState } from "react";

import { SingleChoiceChips } from "@/components/ui/choice-chips";
import { Field, Input } from "@/components/ui/field";
import type { Contact, Person } from "@/lib/api/client";
import { aboutPerson, calledOf, contactOf, isSamePerson, whereFrom } from "@/lib/outreach";

const OTHER = "other";
const NOBODY = { name: null, role: null, email: null, phone: null };

/** With a capital, unless it begins with an address. */
const asSentence = (said: string, { role }: Person) => (role ? said.charAt(0).toUpperCase() + said.slice(1) : said);

/** Whom an email goes to: somebody they know of, or someone they type in. */
export function RecipientPicker({
  people,
  value,
  onChange,
}: {
  people: Person[];
  value: Contact | null;
  onChange: (to: Contact | null) => void;
}) {
  const id = useId();
  // With the address that someone typed in for them, they're still the one who was picked.
  const [picks, setPicks] = useState(() => people.findIndex((person) => isSamePerson(person, value)));
  const picked = people[picks];
  const about = picked && [asSentence(aboutPerson(picked), picked), whereFrom(picked)].filter(Boolean).join(". ");
  const typed = value ?? NOBODY;

  return (
    <div className="space-y-4">
      {people.length ? (
        <div className="space-y-2">
          <SingleChoiceChips
            name={`${id}-to`}
            legend="Who does it go to?"
            options={[
              ...people.map((person, index) => ({ value: String(index), label: calledOf(person) })),
              { value: OTHER, label: "Someone else" },
            ]}
            value={picked ? String(picks) : OTHER}
            onChange={(next) => {
              const index = next === OTHER ? -1 : Number(next);
              setPicks(index);
              onChange(people[index] ? contactOf(people[index]) : null);
            }}
          />
          {about ? <p className="text-xs leading-relaxed text-fg-muted [overflow-wrap:anywhere]">{about}</p> : null}
        </div>
      ) : null}
      {!picked ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field id={`${id}-name`} label={people.length ? "Name" : "Who does it go to?"} optional>
            <Input
              id={`${id}-name`}
              value={typed.name ?? ""}
              maxLength={120}
              autoComplete="off"
              placeholder="Their name"
              onChange={({ target }) => onChange({ ...typed, name: target.value || null })}
            />
          </Field>
          <Field id={`${id}-email`} label="Email address" optional>
            <Input
              id={`${id}-email`}
              type="email"
              value={typed.email ?? ""}
              maxLength={200}
              autoComplete="off"
              placeholder="name@example.com"
              onChange={({ target }) => onChange({ ...typed, email: target.value || null })}
            />
          </Field>
        </div>
      ) : !picked.email ? (
        <Field id={`${id}-email`} label="Email address" optional hint="We don't have one. It's often in the invitation.">
          <Input
            id={`${id}-email`}
            type="email"
            aria-describedby={`${id}-email-hint`}
            value={typed.email ?? ""}
            maxLength={200}
            autoComplete="off"
            onChange={({ target }) => onChange({ ...contactOf(picked), email: target.value || null })}
          />
        </Field>
      ) : null}
    </div>
  );
}
