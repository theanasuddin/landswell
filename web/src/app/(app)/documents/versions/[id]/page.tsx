import type { Metadata } from "next";
import { Suspense } from "react";

import { VersionView } from "@/components/cv-versions/version-view";

export const metadata: Metadata = { title: "Version of your CV" };

// Like a job page, this one depends on its ID, so it renders per request.
export const instant = false;

async function VersionFromParams({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <VersionView id={id} />;
}

export default function VersionPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense>
      <VersionFromParams params={params} />
    </Suspense>
  );
}
