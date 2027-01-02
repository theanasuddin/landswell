"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Command } from "cmdk";
import { KeyRound, LoaderCircle, Plus, Search, Unplug } from "lucide-react";
import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { CheckNote } from "@/components/ui/check-note";
import { MultiChoiceChips } from "@/components/ui/choice-chips";
import { ConfirmDialog, DialogPanel } from "@/components/ui/dialog";
import { describedBy, Field, Input } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { ModelChoices, ModelConnection, WorkKind } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useChangeKey, useDisconnectPlace, usePickModel } from "@/lib/api/models";
import { momentPhrase } from "@/lib/applications";
import { findProgram, forgetHere, type InTheWay, isHere, rememberHere } from "@/lib/local-models";
import { and, fits, KINDS, WORK } from "@/lib/models";

import { ConnectPlace } from "./connect-place";
import { ConnectedGroup } from "./connected-group";
import { InTheWayNote } from "./in-the-way";
import { useOriginsHere } from "./use-origins-here";

/** Their accounts for models, other than the one at OpenRouter, and programs on their computer. */
export function Connections({ choices }: { choices: ModelChoices }) {
  if (!choices.connections.length) return null;
  return (
    <ul className="divide-y divide-line border-y border-line" aria-label="Your other models">
      {choices.connections.map((connection) => (
        <ConnectionRow key={connection.id} connection={connection} choices={choices} />
      ))}
    </ul>
  );
}

function ConnectionRow({ connection, choices }: { connection: ModelConnection; choices: ModelChoices }) {
  const { id, name, address, connected_at, said } = connection;
  const disconnect = useDisconnectPlace();
  const [asking, setAsking] = useState(false);
  const [changing, setChanging] = useState(false);
  const local = isHere(address);
  const origins = useOriginsHere();
  const does = choices.work.filter(({ picked }) => picked?.at === id).map(({ kind }) => WORK[kind].words);
  return (
    <li className="space-y-2 py-3.5">
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0 flex-1 basis-64 space-y-0.5">
          <p className="text-sm font-medium text-fg [overflow-wrap:anywhere]">{name}</p>
          <p className="text-xs leading-relaxed text-fg-muted [overflow-wrap:anywhere]">
            {new URL(address).host}, connected {momentPhrase(connected_at)}.{" "}
            {does.length
              ? `It does the work for ${and(does)}.`
              : "Nothing goes through it yet. Press Change beside the work it should do."}
          </p>
        </div>
        <div className="-mx-2 flex shrink-0 items-center">
          {local ? null : (
            <Button size="sm" variant="ghost" onClick={() => setChanging(true)}>
              <KeyRound aria-hidden="true" />
              New key <span className="sr-only">for {name}</span>
            </Button>
          )}
          <Button size="sm" variant="ghost" onClick={() => setAsking(true)}>
            <Unplug aria-hidden="true" />
            Remove <span className="sr-only">{name}</span>
          </Button>
        </div>
      </div>
      {local && !origins.includes(new URL(address).origin) ? <OnAnotherComputer connection={connection} /> : null}
      {said ? (
        <div role="status">
          <CheckNote className="text-sm!">{said}</CheckNote>
        </div>
      ) : null}
      <NewKey connection={connection} open={changing} onOpenChange={setChanging} />
      <ConfirmDialog
        open={asking}
        onOpenChange={(next) => {
          setAsking(next);
          if (!next) disconnect.reset();
        }}
        title={`Remove ${name}?`}
        description={`Landswell forgets ${local ? "where it is" : "the key"}${does.length ? ", and free models do its work again" : ""}. ${local ? "The program on your computer stays as it is." : "The key itself stays in your account until you delete it there."}`}
        confirm="Remove"
        pending={disconnect.isPending}
        error={messageOf(disconnect.error)}
        onConfirm={() =>
          disconnect.mutate(id, {
            onSuccess: ({ connections }) => {
              setAsking(false);
              // Unless another one uses the same program.
              if (local && !connections.some((each) => isSame(each.address, address))) forgetHere(address);
            },
          })
        }
      />
    </li>
  );
}

const isSame = (one: string, other: string) => new URL(one).origin === new URL(other).origin;

/** The program is on the computer where they connected it. That may be this one in another browser. */
function OnAnotherComputer({ connection }: { connection: ModelConnection }) {
  const [trying, setTrying] = useState(false);
  const [inTheWay, setInTheWay] = useState<InTheWay | null>(null);

  async function look() {
    setTrying(true);
    setInTheWay(null);
    // If it has a key, that's with our server, and here it's enough that the program answers.
    const found = await findProgram(connection.address, "");
    if ("inTheWay" in found) setInTheWay(found.inTheWay);
    else rememberHere(found.address);
    setTrying(false);
  }
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-sm text-fg-muted">
        <p className="min-w-0 flex-1 basis-64 leading-relaxed">
          You connected it in another browser. While you&apos;re in this one, free models do its work.
        </p>
        <Button size="sm" variant="secondary" disabled={trying} onClick={() => void look()}>
          {trying ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          Look for it here
        </Button>
      </div>
      {inTheWay ? <InTheWayNote what={inTheWay} provider={connection.provider} name={connection.name} /> : null}
    </div>
  );
}

function NewKey({
  connection,
  open,
  onOpenChange,
}: {
  connection: ModelConnection;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const id = useId();
  const change = useChangeKey();
  const [key, setKey] = useState("");
  const error = messageOf(change.error) ?? undefined;

  function close() {
    setKey("");
    change.reset();
    onOpenChange(false);
  }
  useOnLeave(() => {
    if (open) close();
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    if (key.trim()) change.mutate({ id: connection.id, key: key.trim() }, { onSuccess: close });
  }

  return (
    <Dialog.Root open={open} onOpenChange={(next) => (next ? onOpenChange(true) : close())}>
      <DialogPanel
        title={`A new key for ${connection.name}`}
        description="It takes the place of the one you have. What you've picked stays as it is."
      >
        <form onSubmit={submit} className="space-y-5" noValidate>
          <Field id={id} label="Key" error={error}>
            <Input
              id={id}
              type="password"
              autoComplete="off"
              data-1p-ignore
              data-lpignore="true"
              value={key}
              onChange={(event) => setKey(event.target.value)}
              {...describedBy(id, { error })}
            />
          </Field>
          <Button type="submit" disabled={change.isPending || !key.trim()}>
            {change.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
            {change.isPending ? "Trying it" : "Save"}
          </Button>
        </form>
      </DialogPanel>
    </Dialog.Root>
  );
}

/** Adding an account, and then saying what it's for. */
export function AddAccount({ choices }: { choices: ModelChoices }) {
  const [open, setOpen] = useState(false);
  const [added, setAdded] = useState<ModelConnection | null>(null);

  function change(next: boolean) {
    setOpen(next);
    if (next) setAdded(null);
  }
  useOnLeave(() => setOpen(false));

  return (
    <>
      <Button variant="secondary" onClick={() => change(true)}>
        <Plus aria-hidden="true" />
        Add your own
      </Button>
      <Dialog.Root open={open} onOpenChange={change}>
        <DialogPanel
          title={added ? `${added.name} is connected` : "Add models of your own"}
          description={
            added
              ? "Now pick a model, and what it should do for you."
              : "Run them on this computer, or use an account you have somewhere."
          }
          className="flex max-w-xl! flex-col overflow-hidden!"
        >
          {added ? (
            <PickFor connection={added} choices={choices} onDone={() => setOpen(false)} />
          ) : (
            <ConnectPlace onDone={setAdded} />
          )}
        </DialogPanel>
      </Dialog.Root>
    </>
  );
}

function PickFor({
  connection,
  choices,
  onDone,
}: {
  connection: ModelConnection;
  choices: ModelChoices;
  onDone: () => void;
}) {
  const pick = usePickModel();
  // What they've picked before stays, unless they say so.
  const free = choices.work.filter(({ picked }) => !picked?.own).map(({ kind }) => kind);
  const [kinds, setKinds] = useState<WorkKind[]>(free.length ? free : KINDS);
  const [typed, setTyped] = useState("");
  return (
    <Command
      label="Models"
      loop
      filter={(_, search, keywords = []) => (fits(search, keywords) ? 1 : 0)}
      className="-mx-6 -mb-6 flex min-h-0 flex-1 flex-col"
    >
      <div className="px-6 pb-5">
        <MultiChoiceChips
          name="kinds"
          legend="What it should do"
          options={KINDS.map((kind) => ({
            value: kind,
            label: WORK[kind].label,
          }))}
          value={kinds}
          onChange={setKinds}
        />
      </div>
      <div className="flex items-center gap-3 border-y border-line px-6">
        <Search className="size-4 shrink-0 text-fg-muted" aria-hidden="true" />
        <Command.Input
          value={typed}
          onValueChange={setTyped}
          maxLength={200}
          placeholder="Find a model, or type its name"
          className="h-12 w-full bg-transparent text-sm text-fg outline-none placeholder:text-fg-muted"
        />
      </div>
      <Command.List
        label="Models"
        className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 pb-3 [scrollbar-width:thin]"
      >
        <ConnectedGroup
          connection={connection}
          typed={typed}
          chosen={null}
          atFirst={12}
          pending={pick.isPending ? pick.variables.name : null}
          onPick={(name) => {
            if (!pick.isPending && kinds.length)
              pick.mutate({ kinds, name, own: true, at: connection.id }, { onSuccess: onDone });
          }}
        />
      </Command.List>
      <div className="space-y-2 border-t border-line px-6 py-4">
        <Problem error={pick.error} />
        <p role="status" className="text-xs leading-relaxed text-fg-muted">
          {pick.isPending
            ? `We're asking it a question or two first, to see how it answers.${isHere(connection.address) ? " That can take a minute, because your computer has to load it." : ""}`
            : kinds.length
              ? "When it can't answer, a free model takes over."
              : "Pick at least one kind of work above."}
        </p>
      </div>
    </Command>
  );
}
