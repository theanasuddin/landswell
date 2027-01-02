import type { Metadata } from "next";
import { Suspense } from "react";

import { CodeForm } from "./code-form";

export const metadata: Metadata = { title: "Sign in" };

/** The second step, for whoever has turned it on in Settings. */
export default function CodePage() {
  return (
    <>
      <h1 className="text-2xl font-bold tracking-tight">One more step</h1>
      <p className="mt-2 text-sm leading-relaxed text-fg-muted">
        Open the app for codes on your phone and type the one for Landswell.
      </p>
      <Suspense fallback={<div className="mt-6 h-40" />}>
        <CodeForm />
      </Suspense>
    </>
  );
}
