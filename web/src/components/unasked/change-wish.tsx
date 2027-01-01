"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { LoaderCircle, Pencil } from "lucide-react";
import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { DialogPanel } from "@/components/ui/dialog";
import { Problem } from "@/components/ui/problem";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { ApplicationDetail, OpenApplicationInput } from "@/lib/api/client";
import { useChangeOpenApplication } from "@/lib/api/unasked";
import { asInput, type Wish } from "@/lib/unasked";

import { WishFields } from "./wish-fields";

function Form({ start, change, onSaved }: {
  start: Wish;
  change: ReturnType<typeof useChangeOpenApplication>;
  onSaved: () => void;
}) {
  const id = useId();
  const [wish, setWish] = useState(start);
  function submit(event: FormEvent) {
    event.preventDefault();
    const body = asInput(wish);
    if (body && !change.isPending) change.mutate(body, { onSuccess: onSaved });
  }
  return (
    <form onSubmit={submit} noValidate className="grid grid-cols-1 gap-6">
      <WishFields id={id} wish={wish} missing={!wish.role} onChange={setWish} />
      <Problem error={change.error} />
      <div>
        <Button type="submit" disabled={change.isPending}>
          {change.isPending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          Save
        </Button>
      </div>
    </form>
  );
}

/** Another kind of work, title or place for an open application. */
export function ChangeWish({
  applicationId,
  unasked,
}: {
  applicationId: string;
  unasked: NonNullable<ApplicationDetail["unasked"]>;
}) {
  const [open, setOpen] = useState(false);
  const change = useChangeOpenApplication(applicationId);
  useOnLeave(() => setOpen(false));
  return (
    <Dialog.Root
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) change.reset();
      }}
    >
      <Dialog.Trigger asChild>
        <Button variant="secondary">
          <Pencil aria-hidden="true" />
          Change
        </Button>
      </Dialog.Trigger>
      <DialogPanel
        title="Change what you're writing about"
        description="A letter that's written already stays as it is until you have a new one written."
      >
        <Form
          start={{
            role: unasked.role as OpenApplicationInput["role"],
            title: unasked.title ?? "",
            location: unasked.location ?? "",
          }}
          change={change}
          onSaved={() => setOpen(false)}
        />
      </DialogPanel>
    </Dialog.Root>
  );
}
