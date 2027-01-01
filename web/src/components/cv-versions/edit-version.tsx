"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { useRef } from "react";

import { ConfirmDialog, DialogPanel } from "@/components/ui/dialog";
import type { CvVersion, CvVersions } from "@/lib/api/client";
import { useDeleteCvVersion, useRenameCvVersion } from "@/lib/api/cv-versions";
import { messageOf } from "@/lib/api/errors";
import { countOf } from "@/lib/agent";

import { VersionForm } from "./version-form";

type OpenProps = { open: boolean; onOpenChange: (open: boolean) => void };

/** What a version is called, and which jobs it's for. */
export function RenameDialog({
  version,
  known,
  open,
  onOpenChange,
}: OpenProps & { version: CvVersion; known: CvVersions }) {
  const first = useRef<HTMLInputElement>(null);
  const rename = useRenameCvVersion(version.id);
  return (
    <Dialog.Root
      open={open}
      onOpenChange={(next) => {
        onOpenChange(next);
        if (!next) rename.reset();
      }}
    >
      <DialogPanel title="Name and jobs" first={first}>
        <VersionForm
          known={known}
          start={{ name: version.name, roles: version.roles }}
          save="Save"
          pending={rename.isPending}
          error={rename.error}
          first={first}
          onSave={(body) => rename.mutate(body, { onSuccess: () => onOpenChange(false) })}
        />
      </DialogPanel>
    </Dialog.Root>
  );
}

export function DeleteDialog({
  version,
  open,
  onOpenChange,
  onGone,
}: OpenProps & { version: CvVersion; onGone?: () => void }) {
  const remove = useDeleteCvVersion();
  const { name, used_by: used } = version;
  return (
    <ConfirmDialog
      open={open}
      onOpenChange={(next) => {
        onOpenChange(next);
        if (!next) remove.reset();
      }}
      title={`Delete ${name}?`}
      description={
        used
          ? `${countOf(used, "application")} ${used === 1 ? "starts" : "start"} from it. A CV that you sent or changed for a job keeps what it says, and the others start from your profile. This can't be undone.`
          : "No application starts from it, and your profile stays as it is. This can't be undone."
      }
      confirm="Delete"
      pending={remove.isPending}
      error={messageOf(remove.error)}
      onConfirm={() =>
        remove.mutate(version.id, {
          onSuccess: () => {
            onOpenChange(false);
            onGone?.();
          },
        })
      }
    />
  );
}
