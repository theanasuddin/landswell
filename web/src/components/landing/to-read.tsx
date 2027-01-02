import { ArrowRight } from "lucide-react";
import Link from "next/link";

const PAGES = [
  {
    href: "/skills",
    title: "What jobs here ask for",
    body: "The skills that open tech jobs in Finland want most, how many need Finnish, and what they pay. Counted every hour.",
  },
  {
    href: "/cv-designs",
    title: "Five CV designs",
    body: "The designs that Landswell sets CVs in, each with an example to download as a PDF or as LaTeX.",
  },
  {
    href: "/applying-in-finland",
    title: "Applying in Finland",
    body: "What to send, how to talk about pay and what nobody may ask you, with a source for each claim.",
  },
] as const;

/** Pages for any job search, also for those who never sign in. */
export function ToRead() {
  return (
    <section aria-labelledby="to-read" className="pb-16 md:pb-24">
      <div className="max-w-prose space-y-2">
        <h2 id="to-read" className="text-3xl font-bold tracking-tight">
          Useful without an account
        </h2>
        <p className="leading-relaxed text-fg-muted">
          If you&apos;re looking for work in Finland, these are for you either way.
        </p>
      </div>
      <ul className="mt-8 grid gap-4 md:grid-cols-3">
        {PAGES.map(({ href, title, body }) => (
          <li key={href}>
            <Link
              href={href}
              className="group flex h-full flex-col gap-2 rounded-xl bg-surface p-5 shadow-sm ring-1 ring-line transition-shadow hover:ring-hue/50"
            >
              <span className="flex items-center justify-between gap-3 font-semibold">
                {title}
                <ArrowRight
                  className="size-4 shrink-0 text-fg-muted transition-transform group-hover:translate-x-0.5"
                  aria-hidden="true"
                />
              </span>
              <span className="text-sm leading-relaxed text-fg-muted">{body}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
