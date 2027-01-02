"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { messageOf } from "@/lib/api/errors";
import { momentPhrase } from "@/lib/applications";
import { newSpareCode, phones, signOutElsewhere, spareCodeMadeAt, turnOff } from "@/lib/second-step";

import { ShownOnce } from "./second-step/shown-once";
import { TurnOn } from "./second-step/turn-on";

const KEY = ["second-step"];

/** How they get in, and how to keep others out. */
export function SecuritySection() {
  return (
    <Card id="sign-in" aria-labelledby="sign-in-title" className="scroll-mt-24">
      <CardHeader
        id="sign-in-title"
        title="Signing in"
        description="There's no password. Whoever can read your email can sign in, unless you add a second step."
      />
      <div className="divide-y divide-line [&>*:first-child]:pt-0 [&>*:last-child]:pb-0 [&>*]:py-5">
        <SecondStep />
        <OtherDevices />
      </div>
    </Card>
  );
}

function SecondStep() {
  const client = useQueryClient();
  const { data, error, refetch } = useQuery({
    queryKey: KEY,
    queryFn: async () => {
      const added = await phones();
      return { since: added[0]?.addedAt ?? null, spareMadeAt: added.length ? await spareCodeMadeAt() : null };
    },
  });
  const [open, setOpen] = useState<"on" | "off" | "spare" | null>(null);
  const again = () => void client.invalidateQueries({ queryKey: KEY });

  const off = useMutation({ mutationFn: turnOff, onSuccess: () => (setOpen(null), again()) });
  const spare = useMutation({ mutationFn: newSpareCode, onSuccess: again });

  return (
    <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
      <div className="min-w-0 max-w-prose space-y-1 text-sm">
        <h3 className="font-medium text-fg">A code from your phone</h3>
        <p className="leading-relaxed text-fg-muted">
          After the link from your email, we ask for six digits from an app on your phone. Nobody gets in with your
          email alone.
        </p>
        {data?.since ? (
          <p className="leading-relaxed text-fg-muted">
            <span className="font-medium text-success">On</span> since {plain(data.since)}.{" "}
            {data.spareMadeAt
              ? `You got your spare code ${momentPhrase(data.spareMadeAt)}.`
              : "You have no spare code yet, so without your phone you can't get in."}
          </p>
        ) : null}
        <Problem error={data ? null : error} />
      </div>
      {!data ? (
        error ? (
          <Button variant="secondary" size="sm" onClick={() => void refetch()}>
            Try again
          </Button>
        ) : (
          <Skeleton className="h-8 w-20 rounded-lg" />
        )
      ) : data.since ? (
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" onClick={() => setOpen("spare")}>
            New spare code
          </Button>
          <Button variant="secondary" size="sm" onClick={() => setOpen("off")}>
            Turn off
          </Button>
        </div>
      ) : (
        <Button variant="secondary" size="sm" onClick={() => setOpen("on")}>
          Turn on
        </Button>
      )}

      <TurnOn open={open === "on"} onClose={() => (setOpen(null), again())} />
      <ConfirmDialog
        open={open === "off"}
        onOpenChange={(now) => (setOpen(now ? "off" : null), off.reset())}
        title="Turn off the second step?"
        description="From then on, the link from your email is enough to sign in. Your spare code stops working too."
        confirm="Turn off"
        pending={off.isPending}
        error={messageOf(off.error)}
        onConfirm={() => off.mutate()}
      />
      <ConfirmDialog
        open={open === "spare" && !spare.data}
        onOpenChange={(now) => (setOpen(now ? "spare" : null), spare.reset())}
        title="Make a new spare code?"
        description="The one you have stops working. Keep the new one somewhere that isn't your phone."
        confirm="Make a new one"
        pending={spare.isPending}
        error={messageOf(spare.error)}
        onConfirm={() => spare.mutate()}
      />
      <ShownOnce code={open === "spare" ? spare.data : undefined} onClose={() => (setOpen(null), spare.reset())} />
    </div>
  );
}

const plain = (iso: string) => momentPhrase(iso).replace(/^on /, "");

function OtherDevices() {
  const leave = useMutation({ mutationFn: signOutElsewhere });
  return (
    <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
      <div className="min-w-0 max-w-prose space-y-1 text-sm">
        <h3 className="font-medium text-fg">Your other devices</h3>
        <p className="leading-relaxed text-fg-muted">
          Lost a laptop, or signed in on somebody else&apos;s? This signs you out everywhere but here, within a minute.
        </p>
        <p role="status" className="font-medium text-success empty:hidden">
          {leave.isSuccess ? "Done. You're only signed in here." : ""}
        </p>
        <Problem error={leave.error} />
      </div>
      <Button variant="secondary" size="sm" disabled={leave.isPending} onClick={() => leave.mutate()}>
        {leave.isPending ? "Signing out" : "Sign out everywhere else"}
      </Button>
    </div>
  );
}
