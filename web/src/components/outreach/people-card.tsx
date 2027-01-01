"use client";

import { LoaderCircle, Pencil, Trash2, UserPlus } from "lucide-react";
import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Dotted } from "@/components/ui/dotted";
import { Field, Input, Textarea } from "@/components/ui/field";
import { LoadError } from "@/components/ui/load-error";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { Person, PersonInput } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useForgetPerson, usePeople, useSavePerson } from "@/lib/api/outreach";
import { dayPhrase } from "@/lib/known-employers";
import { calledOf } from "@/lib/outreach";

const contactLink = "underline decoration-field underline-offset-4 hover:text-accent-text hover:decoration-current";

const FIELDS: { name: "name" | "role" | "email" | "phone"; label: string; like: string; type?: string; most: number }[] = [
  { name: "name", label: "Name", like: "Neea Turunen", most: 120 },
  { name: "role", label: "What they do there", like: "Team lead", most: 160 },
  { name: "email", label: "Email address", like: "neea@example.com", type: "email", most: 200 },
  { name: "phone", label: "Phone", like: "+358", type: "tel", most: 60 },
];

function PersonForm({ employerKey, person, onDone }: { employerKey: string; person: Person | null; onDone: () => void }) {
  const id = useId();
  const save = useSavePerson(employerKey);
  const [said, setSaid] = useState(() => ({
    name: person?.name ?? "",
    role: person?.role ?? "",
    email: person?.email ?? "",
    phone: person?.phone ?? "",
    note: person?.note ?? "",
  }));
  const isSomebody = Boolean(said.name.trim() || said.email.trim());

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!isSomebody || save.isPending) return;
    const body = Object.fromEntries(
      Object.entries(said).map(([name, value]) => [name, value.trim() || null]),
    ) as PersonInput;
    save.mutate({ ...body, id: person?.id ?? undefined }, { onSuccess: onDone });
  }

  return (
    <form onSubmit={submit} className="space-y-4" aria-label={person ? `Change ${calledOf(person)}` : "Add someone"}>
      {FIELDS.map(({ name, label, like, type, most }, index) => (
        <Field key={name} id={`${id}-${name}`} label={label} optional={name !== "name"}>
          <Input
            id={`${id}-${name}`}
            type={type ?? "text"}
            value={said[name]}
            maxLength={most}
            autoComplete="off"
            placeholder={like}
            autoFocus={index === 0}
            onChange={({ target }) => setSaid({ ...said, [name]: target.value })}
          />
        </Field>
      ))}
      <Field id={`${id}-note`} label="Your note" optional>
        <Textarea
          id={`${id}-note`}
          value={said.note}
          maxLength={500}
          placeholder="Met at a meetup in May"
          className="min-h-16! field-sizing-content"
          onChange={({ target }) => setSaid({ ...said, note: target.value })}
        />
      </Field>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="sm" disabled={!isSomebody || save.isPending}>
          {save.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          Save
        </Button>
        <Button size="sm" variant="ghost" onClick={onDone}>
          Cancel
        </Button>
      </div>
      <Problem error={save.error} />
    </form>
  );
}

function PersonLine({ person, onChange, onDelete }: { person: Person; onChange: () => void; onDelete: () => void }) {
  const { name, role, email, phone, note, wrote_at: wroteAt } = person;
  const called = calledOf(person);
  return (
    <div className="flex items-start gap-3 text-sm">
      <div className="min-w-0 flex-1 space-y-0.5 leading-6 [overflow-wrap:anywhere]">
        <h3 className="font-medium text-fg">{called}</h3>
        {role ? <p className="text-fg-muted">{role}</p> : null}
        <Dotted className="text-fg-muted">
          {name && email ? (
            <a href={`mailto:${email}`} className={contactLink}>
              {email}
            </a>
          ) : null}
          {phone ? (
            <a href={`tel:${phone.replace(/[^+\d]/g, "")}`} className={contactLink}>
              {phone}
            </a>
          ) : null}
        </Dotted>
        {note ? <p className="whitespace-pre-line text-fg">{note}</p> : null}
        {wroteAt ? <p className="text-xs leading-6 text-fg-muted">You wrote to them {dayPhrase(wroteAt)}</p> : null}
      </div>
      <div className="-my-1.5 -mr-2 flex shrink-0">
        <Button size="icon" variant="ghost" aria-label={`Change ${called}`} onClick={onChange}>
          <Pencil aria-hidden="true" />
        </Button>
        <Button size="icon" variant="ghost" aria-label={`Delete ${called}`} onClick={onDelete}>
          <Trash2 aria-hidden="true" />
        </Button>
      </div>
    </div>
  );
}

/** The people someone knows at an employer. Only they see them, and no model does. */
export function PeopleCard({ employerKey }: { employerKey: string }) {
  const titleId = useId();
  const { data: people, error, refetch } = usePeople(employerKey);
  const forget = useForgetPerson(employerKey);
  const [open, setOpen] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<Person | null>(null);
  useOnLeave(() => {
    setOpen(null);
    setDeleting(null);
  });
  const close = () => setOpen(null);

  return (
    <Card id="people" aria-labelledby={titleId} className="scroll-mt-24">
      <CardHeader
        id={titleId}
        title="People"
        description="Who you've met or written to. Only you see them, and no model does."
        alone={people?.length === 0 && open === null}
      />
      {people ? (
        <div className="grid grid-cols-1 gap-4">
          {people.length ? (
            <ul aria-label="People" className="divide-y divide-line">
              {people.map((person) => (
                <li key={person.id} className="py-4 first:pt-0">
                  {open === person.id ? (
                    <PersonForm employerKey={employerKey} person={person} onDone={close} />
                  ) : (
                    <PersonLine person={person} onChange={() => setOpen(person.id)} onDelete={() => setDeleting(person)} />
                  )}
                </li>
              ))}
            </ul>
          ) : null}
          {open === "new" ? (
            <PersonForm employerKey={employerKey} person={null} onDone={close} />
          ) : (
            <div>
              <Button size="sm" variant="secondary" onClick={() => setOpen("new")}>
                <UserPlus aria-hidden="true" />
                Add someone
              </Button>
            </div>
          )}
        </div>
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : (
        <Skeleton className="h-16 rounded-lg" />
      )}
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(isOpen) => {
          if (isOpen) return;
          setDeleting(null);
          forget.reset();
        }}
        title={`Delete ${deleting ? calledOf(deleting) : ""}?`}
        description="Emails you've written to them stay the way they are."
        confirm="Delete"
        pending={forget.isPending}
        error={messageOf(forget.error)}
        onConfirm={() => deleting?.id && forget.mutate(deleting.id, { onSuccess: () => setDeleting(null) })}
      />
    </Card>
  );
}
