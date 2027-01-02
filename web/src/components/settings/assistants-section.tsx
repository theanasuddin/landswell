"use client";

import { Unplug } from "lucide-react";
import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Problem } from "@/components/ui/problem";
import { Segmented } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/skeleton";
import { CopyLine, Steps } from "@/components/ui/steps";
import { useAssistants, useSendAssistantAway } from "@/lib/api/assistants";
import type { Assistant } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { momentPhrase } from "@/lib/applications";
import { mayDo } from "@/lib/assistants";
import { minutesAgoLabel } from "@/lib/jobs";

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";

export function AssistantsSection({ inDemo }: { inDemo: boolean }) {
  return (
    <Card id="assistants" aria-labelledby="assistants-title" className="scroll-mt-24">
      <CardHeader
        id="assistants-title"
        title="Use Landswell from Claude or ChatGPT"
        alone={inDemo}
        description={
          inDemo
            ? "With an account you can ask Claude or ChatGPT to find jobs here, read up on them and leave a letter on your board."
            : "Ask the assistant you already have to find jobs here, read up on them and leave a letter on your board. It does the thinking, so this takes nothing from your daily limits for writing."
        }
      />
      {inDemo ? null : <Connecting />}
    </Card>
  );
}

function Connecting() {
  const { data, error, refetch } = useAssistants();
  if (!data) {
    if (!error) return <Skeleton className="h-56 rounded-lg" />;
    return (
      <div className="space-y-3">
        <Problem error={error} />
        <Button variant="secondary" size="sm" onClick={() => void refetch()}>
          Try again
        </Button>
      </div>
    );
  }
  return (
    <div className="space-y-6">
      {data.connected.length ? (
        <ul className="divide-y divide-line border-y border-line" aria-label="Connected apps">
          {data.connected.map((assistant) => (
            <Connected key={assistant.id} assistant={assistant} />
          ))}
        </ul>
      ) : null}
      <HowTo address={data.address} />
    </div>
  );
}

function Connected({ assistant }: { assistant: Assistant }) {
  const { id, name, place, connected_at, used_at } = assistant;
  const sendAway = useSendAssistantAway();
  const [asking, setAsking] = useState(false);
  return (
    <li className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 py-3.5">
      <div className="min-w-0 flex-1 basis-64 space-y-0.5 [overflow-wrap:anywhere]">
        <p className="text-sm font-medium text-fg">{name}</p>
        <p className="text-xs leading-relaxed text-fg-muted">
          {mayDo(assistant)}. {place ? `From ${place}` : "On your computer"}, connected {momentPhrase(connected_at)},
          last here {minutesAgoLabel(used_at)}.
        </p>
      </div>
      <Button size="sm" variant="ghost" className="-mx-2" onClick={() => setAsking(true)}>
        <Unplug aria-hidden="true" />
        Disconnect <span className="sr-only">{name}</span>
      </Button>
      <ConfirmDialog
        open={asking}
        onOpenChange={(next) => {
          setAsking(next);
          if (!next) sendAway.reset();
        }}
        title={`Disconnect ${name}?`}
        description="It can't look at anything here from then on. What it put on your board stays there."
        confirm="Disconnect"
        pending={sendAway.isPending}
        error={messageOf(sendAway.error)}
        onConfirm={() => sendAway.mutate(id, { onSuccess: () => setAsking(false) })}
      />
    </li>
  );
}

type Where = "claude" | "chatgpt" | "other";

const PLACES: { value: Where; label: string }[] = [
  { value: "claude", label: "Claude" },
  { value: "chatgpt", label: "ChatGPT" },
  { value: "other", label: "Another app" },
];

function HowTo({ address }: { address: string }) {
  const [where, setWhere] = useState<Where>("claude");
  return (
    <section aria-labelledby="connect-app-title" className="space-y-4 text-sm leading-relaxed text-fg-muted">
      <div className="space-y-3">
        <h3 id="connect-app-title" className="font-medium text-fg">
          Connect an app
        </h3>
        <Segmented name="assistant" labelledBy="connect-app-title" options={PLACES} value={where} onChange={setWhere} />
      </div>
      {where === "claude" ? (
        <Steps>
          <li>
            Open <Away href="https://claude.ai/customize/connectors">the connectors in Claude</Away>, press Add and then
            Add custom connector.
          </li>
          <li>
            Call it Landswell, and give it this address:
            <CopyLine text={address} />
          </li>
          <li>Go on until it says Connect, and press that. Claude brings you back here to say yes.</li>
        </Steps>
      ) : where === "chatgpt" ? (
        <Steps>
          <li>
            Open <Away href="https://chatgpt.com/plugins">the plugins in ChatGPT</Away> in a browser, press the plus and
            pick Add custom MCP server. If you can&apos;t find it, your plan may not have it.
          </li>
          <li>
            Call it Landswell, pick OAuth, and give it this address:
            <CopyLine text={address} />
          </li>
          <li>Tick the box, create it and connect it. ChatGPT brings you back here to say yes.</li>
        </Steps>
      ) : (
        <div className="space-y-3">
          <p>Any app that speaks MCP can use Landswell. Give it this address, and it opens our page by itself:</p>
          <CopyLine text={address} />
          <p>In Claude Code, run this and then /mcp:</p>
          <CopyLine text={`claude mcp add --transport http landswell ${address}`} />
        </div>
      )}
      <p>
        Then ask it something like &quot;Find three backend jobs in Helsinki on Landswell that fit me, and write a letter
        for the best one&quot;. A letter goes through the same checks as ours, and stays a draft until you&apos;ve read it.
      </p>
    </section>
  );
}

function Away({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className={linkClasses}>
      {children}<span className="sr-only"> (opens in a new tab)</span>
    </a>
  );
}
