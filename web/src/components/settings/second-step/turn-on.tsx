"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { useMutation, useQuery } from "@tanstack/react-query";
import { LoaderCircle } from "lucide-react";
import { type FormEvent, useState } from "react";

import { CodeInput } from "@/components/sign-in/code-input";
import { Button } from "@/components/ui/button";
import { CopyButton } from "@/components/ui/copy-button";
import { DialogPanel } from "@/components/ui/dialog";
import { describedBy, Field } from "@/components/ui/field";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { useOnLeave } from "@/components/ui/use-on-leave";
import { messageOf } from "@/lib/api/errors";
import { addPhone, dropPhone, inGroups, type NewPhone, newSpareCode, provePhone } from "@/lib/second-step";

import { SpareCode } from "./spare-code";

const DIGITS = 6;

/** Scan a picture, type the first code, and keep the spare one. */
export function TurnOn({ open, onClose }: { open: boolean; onClose: () => void }) {
  useOnLeave(() => {
    if (open) onClose();
  });
  return (
    <Dialog.Root open={open} onOpenChange={(now) => !now && onClose()}>
      {open ? <Panel onClose={onClose} /> : null}
    </Dialog.Root>
  );
}

function Panel({ onClose }: { onClose: () => void }) {
  const [proven, setProven] = useState(false);
  return proven ? (
    <DialogPanel
      title="Keep this spare code"
      description="It's on. If your phone is ever gone, this code lets you in once. Write it down or save it now, because we can't show it again."
      className="top-[10dvh] max-w-md"
    >
      <Spare onClose={onClose} />
    </DialogPanel>
  ) : (
    <DialogPanel
      title="Add your phone"
      description="You need an app that shows codes, such as Google Authenticator, Microsoft Authenticator, 1Password or Apple's Passwords."
      className="top-[6dvh] max-w-md"
    >
      <AddPhone onProven={() => setProven(true)} />
    </DialogPanel>
  );
}

function AddPhone({ onProven }: { onProven: () => void }) {
  const phone = useQuery({
    queryKey: ["new-phone"],
    queryFn: addPhone,
    // Each time it's another one.
    gcTime: 0,
    staleTime: Infinity,
    retry: false,
  });
  if (phone.data) return <Scan phone={phone.data} onProven={onProven} />;
  if (!phone.error) return <Skeleton className="h-80 rounded-lg" />;
  return (
    <div className="space-y-3">
      <Problem error={phone.error} />
      <Button variant="secondary" size="sm" onClick={() => void phone.refetch()}>
        Try again
      </Button>
    </div>
  );
}

function Scan({ phone, onProven }: { phone: NewPhone; onProven: () => void }) {
  const [code, setCode] = useState("");
  const prove = useMutation({ mutationFn: () => provePhone(phone.id, code), onSuccess: onProven });

  function submit(event: FormEvent) {
    event.preventDefault();
    if (code.length === DIGITS && !prove.isPending) prove.mutate();
  }

  return (
    <form onSubmit={submit} className="space-y-6">
      <ol className="space-y-6 text-sm">
        <li className="space-y-3">
          <p className="font-medium text-fg">1. Scan this with the app</p>
          <div className="flex flex-wrap items-center gap-5">
            {/* eslint-disable-next-line @next/next/no-img-element -- it's drawn for this moment and never loaded */}
            <img src={phone.picture} alt="Picture to scan with your app" className="size-40 rounded-lg bg-white p-2" />
            <div className="min-w-0 flex-1 basis-40 space-y-2 text-fg-muted">
              <p className="leading-relaxed">
                Are you on that phone now?{" "}
                <a href={phone.link} className="font-medium text-accent-text underline-offset-4 hover:underline">
                  Open the app
                </a>
                , or type this key into it:
              </p>
              <p className="font-mono text-xs leading-relaxed text-fg [overflow-wrap:anywhere]">{inGroups(phone.secret)}</p>
              <CopyButton text={phone.secret} label="Copy the key" />
            </div>
          </div>
        </li>
        <li>
          <Field id="first-code" label="2. Type the code it shows" error={messageOf(prove.error)}>
            <CodeInput
              id="first-code"
              disabled={prove.isPending}
              onCode={setCode}
              {...describedBy("first-code", { error: prove.error })}
            />
          </Field>
        </li>
      </ol>
      <div className="flex justify-end gap-2">
        <Dialog.Close asChild>
          <Button variant="ghost" disabled={prove.isPending} onClick={() => void dropPhone(phone.id)}>
            Cancel
          </Button>
        </Dialog.Close>
        <Button type="submit" disabled={prove.isPending || code.length !== DIGITS}>
          {prove.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          {prove.isPending ? "Checking it" : "Turn on"}
        </Button>
      </div>
    </form>
  );
}

function Spare({ onClose }: { onClose: () => void }) {
  const spare = useQuery({
    queryKey: ["first-spare-code"],
    queryFn: newSpareCode,
    gcTime: 0,
    staleTime: Infinity,
    retry: false,
  });
  return (
    <div className="space-y-6">
      {spare.data ? (
        <SpareCode code={spare.data} />
      ) : spare.error ? (
        <div className="space-y-3">
          <Problem error={spare.error} />
          <Button variant="secondary" size="sm" onClick={() => void spare.refetch()}>
            Try again
          </Button>
        </div>
      ) : (
        <Skeleton className="h-28 rounded-lg" />
      )}
      <div className="flex justify-end">
        <Button onClick={onClose}>{spare.data ? "I've kept it" : "Close"}</Button>
      </div>
    </div>
  );
}
