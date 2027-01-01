"use client";

import { ConfirmDialog } from "@/components/ui/dialog";
import type { Sheet } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useDeleteSheet } from "@/lib/api/sheets";

/** Asks before a document that they made is gone for good. */
export function DeleteSheet({
  sheet,
  open,
  onOpenChange,
  onDeleted,
}: {
  sheet: Sheet;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onDeleted?: () => void;
}) {
  const remove = useDeleteSheet();
  return (
    <ConfirmDialog
      open={open}
      onOpenChange={(next) => {
        onOpenChange(next);
        if (!next) remove.reset();
      }}
      title={`Delete ${sheet.label}?`}
      description="What you wrote in it goes, and that can't be undone. Your profile stays as it is."
      confirm="Delete"
      pending={remove.isPending}
      error={messageOf(remove.error)}
      onConfirm={() =>
        remove.mutate(sheet.id, {
          onSuccess: () => {
            onOpenChange(false);
            onDeleted?.();
          },
        })
      }
    />
  );
}
