"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { useClientValue } from "@/components/ui/use-client-value";
import { employerHref } from "@/lib/known-employers";

/** Where someone was before they looked at an employer. */
const BACK_KEY = "cp:employer-back";

const readBack = () => sessionStorage.getItem(BACK_KEY) ?? "/jobs";

const PLACES = [
  [/^\/jobs\/\d+/, "the job"],
  [/^\/applications\/[^/]+\/interview/, "the interview"],
  [/^\/applications\/./, "your application"],
  [/^\/agent/, "the agent"],
] as const;

/** To an employer's page, which leads back here. */
export function EmployerLink({
  employerKey,
  className,
  children,
}: {
  employerKey: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <Link
      href={employerHref(employerKey)}
      onClick={() => sessionStorage.setItem(BACK_KEY, location.pathname + location.search)}
      className={className}
    >
      {children}
    </Link>
  );
}

export function EmployerBackLink() {
  const href = useClientValue(readBack, "/jobs");
  const place = PLACES.find(([start]) => start.test(href))?.[1] ?? "jobs";
  return (
    <Link
      href={href}
      className="inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg"
    >
      <ArrowLeft className="size-4" aria-hidden="true" />
      Back to {place}
    </Link>
  );
}
