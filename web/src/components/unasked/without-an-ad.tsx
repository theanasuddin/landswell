"use client";

import { createContext, use, type ReactNode } from "react";

import { useApplication } from "@/lib/api/applications";

const WithoutAnAd = createContext(false);

/** Tells everything inside whether there's an ad, so that nothing speaks of one that isn't there. */
export function OpenApplication({ id, children }: { id: string; children: ReactNode }) {
  const { data: application } = useApplication(id);
  return <WithoutAnAd value={Boolean(application?.unasked)}>{children}</WithoutAnAd>;
}

/** Whether this is an open application, to an employer that hasn't advertised a job. */
export function useWithoutAnAd(): boolean {
  return use(WithoutAnAd);
}
