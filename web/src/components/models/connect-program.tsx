"use client";

import { LoaderCircle } from "lucide-react";
import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { describedBy, Field, FieldError, Input } from "@/components/ui/field";
import { Fold } from "@/components/ui/fold";
import type { ModelConnection, ModelProvider } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useConnectPlace } from "@/lib/api/models";
import { findProgram, forgetHere, type InTheWay, originsHere, rememberHere } from "@/lib/local-models";

import { InTheWayNote } from "./in-the-way";

const takeFocus = (element: HTMLElement | null) => element?.focus();

/** Connecting a program on this computer that runs models. The page looks for it first, because only the
 * page can say what's in the way. */
export function ConnectProgram({
  provider,
  onDone,
  onBack,
}: {
  provider: ModelProvider;
  onDone: (connection: ModelConnection) => void;
  onBack: () => void;
}) {
  const id = useId();
  const connect = useConnectPlace();
  const [address, setAddress] = useState(provider.address.replace(/\/v1$/, ""));
  const [key, setKey] = useState("");
  const [trying, setTrying] = useState(false);
  const [inTheWay, setInTheWay] = useState<InTheWay | null>(null);
  const hint = "Where it usually is. Change it only if you have.";

  async function submit(event: FormEvent) {
    event.preventDefault();
    setInTheWay(null);
    connect.reset();
    setTrying(true);
    const found = await findProgram(address, key);
    if ("inTheWay" in found) {
      setInTheWay(found.inTheWay);
    } else {
      const knewIt = originsHere().includes(new URL(found.address).origin);
      // Our server asks the program for its models, and that goes through this page already.
      rememberHere(found.address);
      try {
        const choices = await connect.mutateAsync({
          ...NOTHING,
          provider: provider.id,
          place: found.address,
          key,
        });
        // The newest comes last.
        onDone(choices.connections.at(-1)!);
      } catch {
        if (!knewIt) forgetHere(found.address);
      }
    }
    setTrying(false);
  }

  const error = messageOf(connect.error);
  return (
    <form
      onSubmit={(event) => void submit(event)}
      className="space-y-5 overflow-y-auto border-t border-line pt-5"
      noValidate
    >
      <div className="space-y-1.5">
        <h3 ref={takeFocus} tabIndex={-1} className="font-medium text-fg outline-none">
          {provider.name} on this computer
        </h3>
        <p className="text-sm leading-relaxed text-fg-muted">
          Landswell reaches it through the page you have open here, so keep it open in a tab while something&apos;s
          being written. Your browser may ask whether this page may reach programs on your computer.
        </p>
      </div>
      <Field id={`${id}-place`} label="Address" hint={hint}>
        <Input
          id={`${id}-place`}
          autoComplete="off"
          spellCheck={false}
          value={address}
          onChange={(event) => setAddress(event.target.value)}
          {...describedBy(`${id}-place`, { hint })}
        />
      </Field>
      <Fold label="It wants a key" className="text-sm">
        <Field id={`${id}-key`} label="Key" optional>
          <Input
            id={`${id}-key`}
            type="password"
            autoComplete="off"
            data-1p-ignore
            data-lpignore="true"
            value={key}
            onChange={(event) => setKey(event.target.value)}
          />
        </Field>
      </Fold>
      {inTheWay ? <InTheWayNote what={inTheWay} provider={provider.id} name={programName(provider)} /> : null}
      {error ? <FieldError>{error}</FieldError> : null}
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" disabled={trying || !address.trim()}>
          {trying ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          {trying ? "Looking for it" : "Connect"}
        </Button>
        <Button variant="ghost" onClick={onBack} disabled={trying}>
          Back
        </Button>
      </div>
    </form>
  );
}

const NOTHING = { name: "", speaks: "chat", header: "" } as const;

function programName({ id, name }: ModelProvider): string {
  return id === "here" ? "The program" : name;
}
