"use client";

import * as Dialog from "@radix-ui/react-dialog";

import { Button } from "@/components/ui/button";
import { DialogPanel } from "@/components/ui/dialog";

import { SpareCode } from "./spare-code";

/** A new spare code. We can't show it again, because we only keep a fingerprint of it. */
export function ShownOnce({ code, onClose }: { code: string | undefined; onClose: () => void }) {
  return (
    <Dialog.Root open={code !== undefined} onOpenChange={(open) => !open && onClose()}>
      <DialogPanel
        title="Your new spare code"
        description="Write it down or save it now, because we can't show it again. The old one is useless from here on."
        className="top-[16dvh] max-w-md"
      >
        <div className="space-y-6">
          <SpareCode code={code ?? ""} />
          <div className="flex justify-end">
            <Button onClick={onClose}>I&apos;ve kept it</Button>
          </div>
        </div>
      </DialogPanel>
    </Dialog.Root>
  );
}
