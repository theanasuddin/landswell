"use client";

import { Check, LoaderCircle, Lock } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useState, type ReactNode } from "react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { Button, ButtonLink } from "@/components/ui/button";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { useAnswerAssistant, useWhoAsks } from "@/lib/api/assistants";
import type { AssistantWish, Schemas } from "@/lib/api/client";
import { wishIn } from "@/lib/assistants";
import { endDemo } from "@/lib/demo";

const HELP = "/settings#assistants";

const SEES = [
  "Open jobs, and how well they fit you",
  "Your experience, studies, skills and languages, and what you tell under “More about you”",
  "Your board, with your letters and answers",
  "How you write, and what you've noted about an employer",
];

/** Where someone says whether an app may use Landswell for them. */
export function ConnectView() {
  const params = useSearchParams();
  const wish = wishIn(params);
  const inDemo = useInDemo();
  // The demo's visitor has no account here, whoever else is signed in.
  const { data: app, error } = useWhoAsks(inDemo ? null : wish);

  if (inDemo) {
    return (
      <Words title="You're in the demo">
        <p>An app can only use an account of yours, and the demo belongs to a made-up person.</p>
        <Button
          onClick={() => {
            endDemo();
            window.location.reload();
          }}
        >
          Leave the demo and go on
        </Button>
      </Words>
    );
  }
  if (!wish) {
    return (
      <Words title="Start in the app you want to connect">
        <p>Claude, ChatGPT and other apps bring you here by themselves, once you&apos;ve given them our address.</p>
        <ButtonLink href={HELP}>See how it&apos;s done</ButtonLink>
      </Words>
    );
  }
  if (error) {
    return (
      <Words title="This app can't come in">
        <Problem error={error} />
        <p>Nothing of yours went anywhere.</p>
        <ButtonLink href={HELP} variant="secondary">
          Connect it again
        </ButtonLink>
      </Words>
    );
  }
  return app ? <Question wish={wish} app={app} /> : <Skeleton className="h-96 rounded-lg" />;
}

function Words({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="space-y-5 text-sm leading-relaxed text-fg-muted">
      <h1 className="text-2xl font-bold tracking-tight text-fg [overflow-wrap:anywhere]">{title}</h1>
      {children}
    </div>
  );
}

function Question({ wish, app }: { wish: AssistantWish; app: Schemas["AssistantWishOut"] }) {
  const { name, place, to_change } = app;
  const answer = useAnswerAssistant();
  const [mayChange, setMayChange] = useState(to_change);
  const { isPending, isSuccess, variables } = answer;
  const say = (let_in: boolean) =>
    answer.mutate(
      { ...wish, let_in, may_change: let_in && mayChange },
      { onSuccess: ({ url }) => window.location.assign(url) },
    );

  // A page elsewhere takes over from here. A program on their computer leaves this one open.
  if (isSuccess) {
    return (
      <Words title={variables?.let_in ? `${name} is connected` : `${name} stays out`}>
        <p role="status">
          {place ? `Taking you back to ${place}.` : "You can close this page and go back to the program."}
        </p>
      </Words>
    );
  }
  return (
    <Words title={`Let ${name} use Landswell?`}>
      <p>
        {place ? (
          <>
            It calls itself {name} and takes you back to <Strong>{place}</Strong>.
          </>
        ) : (
          <>
            It calls itself {name}, and it&apos;s <Strong>a program on this computer</Strong>.
          </>
        )}{" "}
        Say yes only if you&apos;ve just started this there yourself.
      </p>
      <div className="space-y-2">
        <h2 className="font-medium text-fg">What it can see</h2>
        <ul className="space-y-2">
          {SEES.map((each) => (
            <li key={each} className="flex gap-2.5">
              <Check className="mt-1 size-3.5 shrink-0" aria-hidden="true" />
              {each}
            </li>
          ))}
        </ul>
      </div>
      <p className="flex gap-2.5">
        <Lock className="mt-1 size-3.5 shrink-0" aria-hidden="true" />
        <span>
          It never gets your name, your contact details, your files, the lowest salary you name, or the people
          you&apos;ll meet.
        </span>
      </p>
      {to_change ? (
        <Switch
          className="border-y border-line py-4"
          label="It can also put things on your board"
          hint="Save and add jobs, move them along, and leave letters and answers there as drafts. It can't delete or send anything."
          checked={mayChange}
          disabled={isPending}
          onChange={(event) => setMayChange(event.target.checked)}
        />
      ) : null}
      <p className="text-xs leading-relaxed">
        What it reads here goes to whoever runs it, by the terms you have with them. You can disconnect it in your
        settings at any time.
      </p>
      <Problem error={answer.error} />
      <div className="flex flex-wrap gap-2">
        <Button disabled={isPending} onClick={() => say(true)}>
          {isPending && variables.let_in ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          Let it in
        </Button>
        <Button variant="secondary" disabled={isPending} onClick={() => say(false)}>
          No, go back
        </Button>
      </div>
    </Words>
  );
}

function Strong({ children }: { children: ReactNode }) {
  return <span className="font-medium text-fg [overflow-wrap:anywhere]">{children}</span>;
}
