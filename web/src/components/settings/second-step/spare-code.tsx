"use client";

import { Download } from "lucide-react";

import { Button } from "@/components/ui/button";
import { CopyButton } from "@/components/ui/copy-button";

const AS_FILE = (code: string) =>
  `Landswell spare code\n\n${code}\n\nIt lets you sign in without your phone, once, together with the link from your email.\nDon't keep it on the phone itself.\n`;

/** The code, large enough to write down. */
export function SpareCode({ code }: { code: string }) {
  function save() {
    const address = URL.createObjectURL(new Blob([AS_FILE(code)], { type: "text/plain" }));
    Object.assign(document.createElement("a"), { href: address, download: "landswell-spare-code.txt" }).click();
    URL.revokeObjectURL(address);
  }
  return (
    <div className="space-y-4">
      <p className="rounded-lg bg-fill px-4 py-5 text-center font-mono text-lg font-medium tracking-wider text-fg ring-1 ring-line [overflow-wrap:anywhere]">
        {code}
      </p>
      <div className="flex flex-wrap gap-2">
        <CopyButton text={code} />
        <Button size="sm" variant="secondary" onClick={save}>
          <Download aria-hidden="true" />
          Save as a file
        </Button>
      </div>
    </div>
  );
}
