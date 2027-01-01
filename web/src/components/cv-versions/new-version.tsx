"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { DialogPanel } from "@/components/ui/dialog";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { CvVersions } from "@/lib/api/client";
import { useAddCvVersion } from "@/lib/api/cv-versions";
import { versionHref } from "@/lib/cv-versions";

import { VersionForm } from "./version-form";

/** Begin a version of their CV, and go on to change it. */
export function NewVersion({ known }: { known: CvVersions }) {
  const router = useRouter();
  const first = useRef<HTMLInputElement>(null);
  const add = useAddCvVersion();
  const [open, setOpen] = useState(false);
  useOnLeave(() => setOpen(false));
  return (
    <Dialog.Root
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) add.reset();
      }}
    >
      <Dialog.Trigger asChild>
        <Button size="sm" variant="secondary" disabled={known.items.length >= known.at_most}>
          <Plus aria-hidden="true" />
          New version
        </Button>
      </Dialog.Trigger>
      <DialogPanel
        title="New version of your CV"
        description="It starts as your profile, with the skills that these jobs ask for most on top. You change the rest."
        first={first}
      >
        <VersionForm
          known={known}
          start={{ name: "", roles: [] }}
          save="Make it"
          pending={add.isPending}
          error={add.error}
          first={first}
          onSave={(body) =>
            add.mutate({ ...body, application: null }, { onSuccess: ({ id }) => router.push(versionHref(id)) })
          }
        />
      </DialogPanel>
    </Dialog.Root>
  );
}
