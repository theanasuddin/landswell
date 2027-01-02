"use client";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useMe } from "@/lib/api/queries";

import { useTour } from "./tour-context";

/** Offers the tour once. Either answer makes it go away for good. */
export function TourOffer() {
  const { data: me } = useMe();
  const { start, decline } = useTour();
  if (!me || me.toured) return null;
  return (
    <Card aria-labelledby="tour-offer" className="flex flex-col gap-4 sm:flex-row sm:items-center sm:gap-8">
      <div className="flex-1 space-y-1">
        <h2 id="tour-offer" className="text-lg font-semibold leading-tight text-fg">
          Want to see what&apos;s where?
        </h2>
        <p className="text-sm text-fg-muted">Six stops, about a minute. You can take it again from the search.</p>
      </div>
      <div className="flex items-center gap-2">
        <Button variant="secondary" onClick={start}>
          Show me around
        </Button>
        <Button variant="ghost" onClick={decline}>
          No, thanks
        </Button>
      </div>
    </Card>
  );
}
