import type { Metadata } from "next";
import { Suspense } from "react";

import { BeginView } from "@/components/unasked/begin-view";

export const metadata: Metadata = { title: "Open application" };

export default function OpenApplicationPage() {
  // The view reads the employer from the address bar, which needs a Suspense boundary.
  return (
    <Suspense>
      <BeginView />
    </Suspense>
  );
}
