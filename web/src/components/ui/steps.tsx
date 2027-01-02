import type { ReactNode } from "react";

import { CopyButton } from "./copy-button";

/** What to do somewhere else, one thing after the other. */
export function Steps({ children }: { children: ReactNode }) {
  return <ol className="list-decimal space-y-3 pl-5 marker:text-fg-muted">{children}</ol>;
}

/** An address or a command to take along. */
export function CopyLine({ text }: { text: string }) {
  return (
    <div className="mt-2 flex flex-col items-start gap-2 sm:flex-row">
      <pre className="w-full min-w-0 whitespace-pre-wrap rounded-lg bg-surface px-3 py-2 font-mono text-xs leading-relaxed text-fg ring-1 ring-line [overflow-wrap:anywhere] sm:w-auto sm:flex-1">
        {text}
      </pre>
      <CopyButton text={text} />
    </div>
  );
}
