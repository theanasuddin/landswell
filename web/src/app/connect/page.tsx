import type { Metadata } from "next";
import { Suspense } from "react";

import { ConnectView } from "@/components/assistants/connect-view";
import { QueryProvider } from "@/components/shell/query-provider";
import { CardFrame } from "@/components/sign-in/card-frame";
import { Skeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = { title: "Connect an app" };

/** Where Claude, ChatGPT and the like send someone who wants to use Landswell from there. */
export default function ConnectPage() {
  return (
    <CardFrame wide>
      <QueryProvider>
        <Suspense fallback={<Skeleton className="h-96 rounded-lg" />}>
          <ConnectView />
        </Suspense>
      </QueryProvider>
    </CardFrame>
  );
}
