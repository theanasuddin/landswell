import type { ReactNode } from "react";

import { linkClasses } from "./frame";

export type Chapter = { id: string; title: string; body: ReactNode };

/** A link to where a claim comes from. */
export function Source({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} className={linkClasses}>
      {children}
    </a>
  );
}

/** A long text in chapters, with a list of them that stays in sight where there's room. */
export function Guide({ chapters }: { chapters: Chapter[] }) {
  return (
    <div className="grid grid-cols-1 gap-10 border-t border-line pt-10 md:grid-cols-[13rem_minmax(0,1fr)] md:gap-14">
      <nav aria-labelledby="in-this-guide" className="text-sm md:sticky md:top-8 md:self-start">
        <p id="in-this-guide" className="mb-3 font-medium">
          In this guide
        </p>
        <ol className="space-y-2 border-l border-line">
          {chapters.map(({ id, title }) => (
            <li key={id} className="pl-4">
              <a href={`#${id}`} className="leading-6 text-fg-muted transition-colors hover:text-fg">
                {title}
              </a>
            </li>
          ))}
        </ol>
      </nav>
      <div className="max-w-prose space-y-12 pb-4">
        {chapters.map(({ id, title, body }) => (
          <section key={id} aria-labelledby={id} className="space-y-4 leading-relaxed text-fg-muted">
            <h2 id={id} className="scroll-mt-8 text-2xl font-bold tracking-tight text-fg">
              {title}
            </h2>
            {body}
          </section>
        ))}
      </div>
    </div>
  );
}
