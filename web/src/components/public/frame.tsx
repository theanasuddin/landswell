import Link from "next/link";
import type { ReactNode } from "react";

import { Logo } from "@/components/brand/logo";
import { ThemeMenu } from "@/components/theme/theme-menu";
import { ButtonLink } from "@/components/ui/button";
import { Glow } from "@/components/ui/glow";
import { cn } from "@/lib/cn";
import { AUTHOR, REPOSITORY } from "@/lib/site";

/** Links inside a text. */
export const linkClasses = "text-fg underline decoration-dotted underline-offset-4 hover:text-accent-text";

const TO_READ = [
  { href: "/skills", label: "What jobs ask for" },
  { href: "/cv-designs", label: "CV designs" },
  { href: "/applying-in-finland", label: "Applying in Finland" },
] as const;

const COLUMNS: { title: string; links: { href: string; label: string }[] }[] = [
  {
    title: "Landswell",
    links: [
      { href: "/", label: "How it works" },
      { href: "/demo", label: "Demo" },
      { href: "/film", label: "Film" },
    ],
  },
  { title: "For any job search", links: [...TO_READ] },
  {
    title: "Behind it",
    links: [
      { href: REPOSITORY, label: "Source code" },
      { href: "/privacy", label: "Privacy" },
      { href: "/status", label: "Status" },
    ],
  },
];

const WIDTHS = { text: "max-w-3xl", wide: "max-w-5xl" };

/** What stands around every page that needs no account. */
export function PublicFrame({
  width = "wide",
  here,
  children,
}: {
  width?: keyof typeof WIDTHS;
  /** The page's own address, for the links in the header. */
  here: string;
  children: ReactNode;
}) {
  return (
    <div className="relative isolate flex min-h-dvh flex-col overflow-x-clip">
      <Glow />
      <header className="mx-auto flex w-full max-w-5xl items-center justify-between gap-6 px-5 py-6 md:px-10">
        <Logo />
        <div className="flex items-center gap-2">
          <nav aria-label="Pages for any job search" className="mr-3 hidden gap-5 text-sm md:flex">
            {TO_READ.map(({ href, label }) => (
              <Link
                key={href}
                href={href}
                aria-current={href === here ? "page" : undefined}
                className="text-fg-muted transition-colors hover:text-fg aria-[current=page]:text-fg"
              >
                {label}
              </Link>
            ))}
          </nav>
          <ThemeMenu align="end" className="max-sm:hidden" />
          <ButtonLink href="/sign-in" variant="secondary" size="sm">
            Sign in
          </ButtonLink>
        </div>
      </header>
      <main className={cn("mx-auto w-full flex-1 px-5 md:px-10", WIDTHS[width])}>{children}</main>
      <Footer />
    </div>
  );
}

function Footer() {
  return (
    <footer className="mx-auto w-full max-w-5xl px-5 text-sm text-fg-muted md:px-10">
      <div className="grid gap-x-10 gap-y-8 border-t border-line py-10 sm:grid-cols-[1.4fr_2fr]">
        <div className="max-w-xs space-y-3 leading-relaxed">
          <p>
            Built by{" "}
            <a href={AUTHOR.url} className={linkClasses}>
              {AUTHOR.name}
            </a>
            . The jobs come from the public feeds of employers and job sites.
          </p>
        </div>
        <nav aria-label="All pages" className="grid grid-cols-2 gap-x-6 gap-y-8 sm:grid-cols-3">
          {COLUMNS.map(({ title, links }) => (
            <div key={title} className="space-y-2.5">
              <p className="font-medium text-fg">{title}</p>
              <ul className="space-y-2">
                {links.map(({ href, label }) => (
                  <li key={href}>
                    <Link href={href} className="leading-6 transition-colors hover:text-fg">
                      {label}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>
      </div>
    </footer>
  );
}
