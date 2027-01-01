import type { Metadata } from "next";
import { Suspense } from "react";

import { EmployerView } from "@/components/employers/employer-view";

export const metadata: Metadata = { title: "Employer" };

// Each page depends on its key, and the sidebar reads the path, so the route renders per request
// instead of from a prerendered shell.
export const instant = false;

async function EmployerFromParams({ params }: { params: Promise<{ key: string }> }) {
  const { key } = await params;
  return <EmployerView employerKey={key} />;
}

export default function EmployerPage({ params }: { params: Promise<{ key: string }> }) {
  return (
    <Suspense>
      <EmployerFromParams params={params} />
    </Suspense>
  );
}
