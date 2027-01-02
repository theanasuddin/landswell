import type { ReactNode } from "react";

import { OpenDemo } from "@/components/demo/open-demo";
import { HairlineFrame } from "@/components/ui/hairline-frame";

/** What the app itself could do about all of this, at the end of a page. */
export function TryIt({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-labelledby="try-it" className="pb-20 pt-4">
      <div className="relative">
        <HairlineFrame />
        <div className="space-y-6 rounded-xl bg-surface/60 p-6 shadow-sm ring-1 ring-line md:p-10">
          <div className="max-w-xl space-y-3">
            <h2 id="try-it" className="text-2xl font-bold tracking-tight">
              {title}
            </h2>
            <div className="space-y-3 leading-relaxed text-fg-muted">{children}</div>
          </div>
          <OpenDemo>Try the demo</OpenDemo>
        </div>
      </div>
    </section>
  );
}
