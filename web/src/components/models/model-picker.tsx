"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { Command } from "cmdk";
import { ChevronsDown, Search } from "lucide-react";
import { useRef, useState, type RefObject } from "react";

import { Button } from "@/components/ui/button";
import { DialogPanel } from "@/components/ui/dialog";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import { useClientValue } from "@/components/ui/use-client-value";
import { useOnLeave } from "@/components/ui/use-on-leave";
import type { ModelChoices, Offer, OfferedModel, WorkKind } from "@/lib/api/client";
import { useCredit, useOfferedModels, usePickModel } from "@/lib/api/models";
import { AUTOMATIC, creditPage, fits, ourPickFor, priceOf, usually, WORK } from "@/lib/models";

import { ConnectButton } from "./connect-button";
import { ConnectPlace } from "./connect-place";
import { ConnectedGroup } from "./connected-group";
import { groupClasses, itemClasses, ModelRow } from "./model-row";

/** So many of them, until someone wants to see them all. */
const AT_FIRST = 8;

const TESTS = "https://artificialanalysis.ai/methodology/intelligence-benchmarking";
/** Where people say at OpenRouter who may keep what. */
const privacyAt = (connectAt: string) => new URL("/settings/privacy", connectAt).toString();

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";

/** Where there's no keyboard on the screen that would cover half of the list. */
const hasMouse = () => window.matchMedia("(pointer: fine)").matches;

/** What some of them stand out for. The last word counts, so the strongest is called that. */
function marksIn(offer: Offer): Map<string | null, string> {
  return new Map([
    [offer.best_free, "Best free one"],
    [offer.best_for_its_price, "Best for its price"],
    [offer.strongest, "Strongest"],
  ]);
}

function List({
  kind,
  choices,
  offered,
  box,
  from,
  onDone,
  onNeedsAccount,
  onAdd,
}: {
  kind: WorkKind;
  choices: ModelChoices;
  offered: ReturnType<typeof useOfferedModels>;
  box: RefObject<HTMLInputElement | null>;
  /** The model they've come back from. */
  from: string | null;
  onDone: () => void;
  onNeedsAccount: (model: OfferedModel) => void;
  /** They want to bring an account from somewhere else. */
  onAdd: () => void;
}) {
  const pick = usePickModel();
  const offer = offered.data;
  const models = offer?.models ?? [];
  const marks = offer ? marksIn(offer) : new Map<string | null, string>();
  // The ones that stand out come first, then the others from strong to weak.
  const inOrder = [...models.filter(({ name }) => marks.has(name)), ...models.filter(({ name }) => !marks.has(name))];

  const list = useRef<HTMLDivElement>(null);
  const [typed, setTyped] = useState("");
  const [everything, setEverything] = useState(inOrder.findIndex(({ name }) => name === from) >= AT_FIRST);
  const { picked, usual } = choices.work.find((work) => work.kind === kind)!;
  // The one that Enter would pick.
  const [at, setAt] = useState(
    from ?? (picked ? [picked.at ?? (picked.own ? "" : "shared"), picked.name].join(" ").trim() : AUTOMATIC),
  );
  const canConnect = choices.connect_at !== null;
  // The one they've just added.
  const fresh = choices.connections.find(({ id }) => id === from);
  const connected = choices.account !== null && choices.account.trouble !== "disconnected";

  const { data: credit } = useCredit(connected);
  const isPicked = (model: OfferedModel) => picked?.own === true && !picked.at && picked.name === model.name;
  // Whoever types a name looks among all of them.
  const shown = everything || typed.trim() ? inOrder : inOrder.filter((model, at) => at < AT_FIRST || isPicked(model));
  const strongest = models.find(({ name }) => name === offer?.strongest)?.strength;

  function showAll() {
    const next = inOrder.find((model) => !shown.includes(model))!.name;
    const top = list.current?.scrollTop ?? 0;
    setEverything(true);
    // Once the line that was pressed is gone, the list goes back to its first one by itself. People go on
    // where they were, with the first model that wasn't there before.
    requestAnimationFrame(() => {
      setAt(next);
      if (!list.current) return;
      list.current.scrollTop = top;
      const rows = [...list.current.querySelectorAll("[cmdk-item]")];
      rows.find((row) => row.getAttribute("data-value") === next)?.scrollIntoView({ block: "nearest" });
    });
  }

  function choose(name: string | null, own = false, at?: string) {
    if (!pick.isPending) pick.mutate({ kinds: [kind], name, own, ...(at ? { at } : {}) }, { onSuccess: onDone });
  }
  const isPending = (name: string | null, own = false) =>
    pick.isPending && !pick.variables.at && pick.variables.name === name && Boolean(pick.variables.own) === own;

  return (
    <Command
      label="Models"
      loop
      value={at}
      onValueChange={setAt}
      filter={(_, search, keywords = []) => (fits(search, keywords) ? 1 : 0)}
      className="-mx-6 -mb-6 flex min-h-0 flex-1 flex-col"
    >
      <div className="flex items-center gap-3 border-y border-line px-6">
        <Search className="size-4 shrink-0 text-fg-muted" aria-hidden="true" />
        <Command.Input
          ref={box}
          value={typed}
          onValueChange={setTyped}
          maxLength={80}
          placeholder="Find a model, or who makes it"
          className="h-12 w-full bg-transparent text-sm text-fg outline-none placeholder:text-fg-muted"
        />
      </div>
      <Command.List
        ref={list}
        label="Models"
        className="relative min-h-0 flex-1 scroll-py-10 overflow-y-auto overscroll-contain px-3 pb-3 [scrollbar-width:thin]"
      >
        <Command.Empty className="px-3 py-6 text-sm leading-relaxed text-fg-muted">
          {offered.isLoading
            ? "Looking for it."
            : "There's none of that name. We only list models that can do this work and keep nothing of what they read."}
        </Command.Empty>
        <Command.Group heading="Free, and shared by everyone here" className={groupClasses}>
          <ModelRow
            value={AUTOMATIC}
            title={AUTOMATIC}
            about={`${usually(usual)}.`}
            words={["free"]}
            chosen={!picked}
            pending={isPending(null)}
            onPick={() => choose(null)}
          />
          {usual.map(({ name, title }) => (
            <ModelRow
              key={name}
              value={`shared ${name}`}
              title={title}
              about={`${ourPickFor(choices, name) ?? "Free"}.`}
              words={["free"]}
              chosen={picked?.own === false && picked.name === name}
              pending={isPending(name)}
              onPick={() => choose(name)}
            />
          ))}
        </Command.Group>
        {[...choices.connections].sort((one, other) => Number(other === fresh) - Number(one === fresh)).map((connection) => (
          <ConnectedGroup
            key={connection.id}
            connection={connection}
            typed={typed}
            chosen={picked?.at === connection.id ? picked.name : null}
            pending={pick.isPending && pick.variables.at === connection.id ? pick.variables.name : null}
            onPick={(name) => choose(name, true, connection.id)}
          />
        ))}
        {canConnect ? (
          <Command.Group heading="Through your own account at OpenRouter" className={groupClasses}>
            {offered.isPending ? (
              <div className="space-y-2 px-3 py-1" aria-hidden="true">
                <Skeleton className="h-11 rounded-lg" />
                <Skeleton className="h-11 rounded-lg" />
                <Skeleton className="h-11 rounded-lg" />
              </div>
            ) : null}
            {shown.map((model) => (
              <ModelRow
                key={model.name}
                value={model.name}
                title={model.title}
                about={`${model.maker}, ${priceOf(model, kind)}${model.free ? "" : ` for ${WORK[kind].one}`}`}
                mark={marks.get(model.name)}
                strength={
                  model.strength && strongest
                    ? { number: model.strength, share: model.strength / strongest }
                    : undefined
                }
                words={[model.maker, model.name, ...(model.free ? ["free"] : [])]}
                chosen={isPicked(model)}
                pending={isPending(model.name, true)}
                onPick={() => (connected ? choose(model.name, true) : onNeedsAccount(model))}
              />
            ))}
            {shown.length < inOrder.length && !typed.trim() ? (
              <Command.Item value="show all" onSelect={showAll} className={itemClasses}>
                <ChevronsDown className="mt-0.5 size-4 shrink-0 text-fg-muted" aria-hidden="true" />
                <span className="text-fg-muted">Show all {inOrder.length}</span>
              </Command.Item>
            ) : null}
          </Command.Group>
        ) : null}
      </Command.List>
      {canConnect || pick.error ? (
        <div className="space-y-3 border-t border-line px-6 py-4">
          <Problem error={pick.error} />
          {fresh && !pick.isPending && !pick.error ? (
            <p role="status" className="text-sm text-fg">
              {fresh.name} is connected. Pick one of its models for {WORK[kind].words}.
            </p>
          ) : null}
          {pick.isPending && pick.variables.at ? (
            <p role="status" className="text-sm text-fg">
              We&apos;re asking it a question or two first, to see how it answers.
            </p>
          ) : null}
          {offered.error ? (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <Problem error={offered.error} />
              <Button size="sm" variant="secondary" onClick={() => void offered.refetch()}>
                Try again
              </Button>
            </div>
          ) : canConnect ? (
            <div className="space-y-2 text-xs leading-relaxed text-fg-muted">
              {connected && credit?.has_paid === false ? (
                <p className="text-fg">
                  There&apos;s no credit in your OpenRouter account yet, so only its free models answer.{" "}
                  <a href={creditPage(choices.account!.page)} target="_blank" rel="noopener noreferrer" className={linkClasses}>
                    Add some <span className="sr-only">(opens in a new tab)</span>
                  </a>
                </p>
              ) : null}
              <p>
                The numbers say how strong a model is in{" "}
                <a href={TESTS} target="_blank" rel="noopener noreferrer" className={linkClasses}>
                  Artificial Analysis&apos; tests <span className="sr-only">(opens in a new tab)</span>
                </a>{" "}
                of knowledge, science and code. They don&apos;t say how well it writes.
              </p>
              <p>
                Do you have a key from OpenAI, Anthropic, Google or anyone else, or models on this computer?{" "}
                <button type="button" onClick={onAdd} className={linkClasses}>
                  Add yours
                </button>
              </p>
              {offer && !offer.strict ? (
                <p>
                  OpenRouter doesn&apos;t tell us right now which companies hold on to a text for a while to look for
                  misuse. To rule those out, pick &quot;ZDR only&quot; in{" "}
                  <a href={privacyAt(choices.connect_at!)} target="_blank" rel="noopener noreferrer" className={linkClasses}>
                    your privacy settings there <span className="sr-only">(opens in a new tab)</span>
                  </a>
                  .
                </p>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}
    </Command>
  );
}

const takeFocus = (element: HTMLElement | null) => element?.focus();

/** They've picked one that takes an account, and there's none yet. */
function NeedsAccount({
  kind,
  model,
  connectAt,
  onBack,
}: {
  kind: WorkKind;
  model: OfferedModel;
  connectAt: string;
  onBack: () => void;
}) {
  const { one, takes } = WORK[kind];
  return (
    <div className="space-y-5 overflow-y-auto border-t border-line pt-5">
      {/* The row that had the focus is gone. */}
      <h3 ref={takeFocus} tabIndex={-1} className="font-medium text-fg outline-none">
        {model.title} takes an account at OpenRouter
      </h3>
      <div className="space-y-3 text-sm leading-relaxed text-fg-muted">
        <p>
          That&apos;s one account for the models of some sixty companies. You sign in there, or make one, and say yes to
          Landswell.
        </p>
        <p>
          {model.free
            ? `This model is free there, for up to 50 questions a day. ${takes}`
            : `You pay OpenRouter for what you use, and Landswell adds nothing. With this model that's ${priceOf(model, kind)} for ${one}.`}
        </p>
        <p>
          Landswell gets a key of its own. You can give it a limit there, or take it back at any time. When you&apos;re
          back here, {model.title} is picked.
        </p>
      </div>
      <div className="flex flex-wrap items-start gap-2">
        <ConnectButton connectAt={connectAt} wanted={{ kinds: [kind], name: model.name, title: model.title }} />
        <Button variant="ghost" onClick={onBack}>
          Back to the list
        </Button>
      </div>
    </div>
  );
}

/** What becomes of a text. For the accounts they've brought themselves, we can't say. */
function aboutKeeping({ connections, connect_at: connectAt }: ModelChoices, offer: Offer | undefined): string {
  if (connections.length)
    return "None of the free ones learns from what it reads. For accounts of your own, that's in the company's terms.";
  return !connectAt || offer?.strict === false
    ? "None of these learns from what it reads."
    : "None of these learns from what it reads, and those at OpenRouter don't keep it either.";
}

/** The models that can do one kind of work, to pick one from. */
export function ModelPicker({
  kind,
  choices,
  open,
  onOpenChange,
}: {
  kind: WorkKind;
  choices: ModelChoices;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const box = useRef<HTMLInputElement>(null);
  const mouse = useClientValue(hasMouse, false);
  const offered = useOfferedModels(open && choices.connect_at !== null);
  const [without, setWithout] = useState<OfferedModel | null>(null);
  const [from, setFrom] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  function change(next: boolean) {
    onOpenChange(next);
    if (next) return;
    setWithout(null);
    setFrom(null);
    setAdding(false);
  }
  function goBack() {
    setFrom(without!.name);
    setWithout(null);
    if (mouse) requestAnimationFrame(() => box.current?.focus());
  }
  useOnLeave(() => {
    if (open) change(false);
  });

  return (
    <Dialog.Root open={open} onOpenChange={change}>
      <DialogPanel
        title={adding ? "Add models of your own" : WORK[kind].title}
        description={
          adding ? "Run them on this computer, or use an account you have somewhere." : aboutKeeping(choices, offered.data)
        }
        first={mouse ? box : undefined}
        className="flex max-w-xl! flex-col overflow-hidden!"
      >
        {without && choices.connect_at ? (
          <NeedsAccount
            kind={kind}
            model={without}
            connectAt={choices.connect_at}
            onBack={goBack}
          />
        ) : adding ? (
          <ConnectPlace
            onDone={({ id }) => {
              setFrom(id);
              setAdding(false);
            }}
            onBack={() => setAdding(false)}
          />
        ) : (
          <List
            kind={kind}
            choices={choices}
            offered={offered}
            box={box}
            from={from}
            onDone={() => change(false)}
            onNeedsAccount={setWithout}
            onAdd={() => setAdding(true)}
          />
        )}
      </DialogPanel>
    </Dialog.Root>
  );
}
