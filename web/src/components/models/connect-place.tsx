"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Command } from "cmdk";
import { ChevronRight, Laptop, LoaderCircle, Search, Server } from "lucide-react";
import { useId, useState } from "react";
import { useForm } from "react-hook-form";

import { applyServerErrors } from "@/components/forms/apply-server-errors";
import { Button } from "@/components/ui/button";
import { describedBy, Field, FieldError, Input, Select } from "@/components/ui/field";
import { Fold } from "@/components/ui/fold";
import { Problem } from "@/components/ui/problem";
import { Skeleton } from "@/components/ui/skeleton";
import type { ModelConnection, ModelProvider } from "@/lib/api/client";
import { useConnectPlace, usePlaces } from "@/lib/api/models";
import { fits, FORMATS, placeSchema, PLACE_FIELDS, type PlaceValues } from "@/lib/models";

import { ConnectProgram } from "./connect-program";
import { groupClasses, itemClasses } from "./model-row";

const linkClasses = "font-medium text-accent-text underline-offset-4 hover:underline";
const takeFocus = (element: HTMLElement | null) => element?.focus();

/** A server that isn't on the list. */
const CUSTOM = "custom";

/** Connecting a program on this computer or an account anywhere: which one, and then its address or
 * its key. */
export function ConnectPlace({
  onDone,
  onBack,
}: {
  onDone: (connection: ModelConnection) => void;
  onBack?: () => void;
}) {
  const places = usePlaces();
  const [picked, setPicked] = useState<ModelProvider | typeof CUSTOM | null>(null);
  const programs = places.data?.providers.filter(({ here }) => here) ?? [];
  const companies = places.data?.providers.filter(({ here }) => !here) ?? [];
  if (picked && picked !== CUSTOM && picked.here) {
    return <ConnectProgram provider={picked} onDone={onDone} onBack={() => setPicked(null)} />;
  }
  if (picked)
    return <PlaceForm provider={picked === CUSTOM ? null : picked} onDone={onDone} onBack={() => setPicked(null)} />;
  return (
    <Command
      label="Companies"
      loop
      filter={(_, search, keywords = []) => (fits(search, keywords) ? 1 : 0)}
      className="-mx-6 -mb-6 flex min-h-0 flex-1 flex-col"
    >
      <div className="flex items-center gap-3 border-y border-line px-6">
        <Search className="size-4 shrink-0 text-fg-muted" aria-hidden="true" />
        <Command.Input
          ref={takeFocus}
          maxLength={80}
          placeholder="Find a company or a program"
          className="h-12 w-full bg-transparent text-sm text-fg outline-none placeholder:text-fg-muted"
        />
      </div>
      <Command.List
        label="Companies"
        className="min-h-0 flex-1 overflow-y-auto overscroll-contain p-3 [scrollbar-width:thin]"
      >
        {places.data ? null : places.error ? (
          <div className="px-3 py-4">
            <Problem error={places.error} />
          </div>
        ) : (
          <div className="space-y-2 px-3 py-1" aria-hidden="true">
            <Skeleton className="h-9 rounded-lg" />
            <Skeleton className="h-9 rounded-lg" />
            <Skeleton className="h-9 rounded-lg" />
          </div>
        )}
        {programs.length ? (
          <Command.Group heading="On this computer" className={groupClasses}>
            {programs.map((provider) => (
              <Command.Item
                key={provider.id}
                value={provider.id}
                keywords={[provider.name, "this computer", "local", "laptop", "llama.cpp", "vllm", "jan", "localhost"]}
                onSelect={() => setPicked(provider)}
                className={`${itemClasses} items-center!`}
              >
                <Laptop className="size-4 shrink-0 text-fg-muted" aria-hidden="true" />
                <span className="min-w-0 flex-1 font-medium text-fg">{provider.name}</span>{" "}
                <span className="text-xs text-fg-muted">{provider.id === "here" ? "llama.cpp, Jan, vLLM" : null}</span>
                <ChevronRight className="size-4 shrink-0 text-fg-muted" aria-hidden="true" />
              </Command.Item>
            ))}
          </Command.Group>
        ) : null}
        {companies.length ? (
          <Command.Group heading="With a key" className={groupClasses}>
            {companies.map((provider) => (
              <Command.Item
                key={provider.id}
                value={provider.id}
                keywords={[provider.name, provider.home, provider.id]}
                onSelect={() => setPicked(provider)}
                className={`${itemClasses} items-center!`}
              >
                <span className="min-w-0 flex-1 font-medium text-fg">{provider.name}</span>{" "}
                <span className="text-xs text-fg-muted">{provider.home}</span>
                <ChevronRight className="size-4 shrink-0 text-fg-muted" aria-hidden="true" />
              </Command.Item>
            ))}
          </Command.Group>
        ) : null}
        <Command.Item
          value={CUSTOM}
          keywords={["another", "other", "custom", "server", "address", "vllm", "litellm", "url", "compatible"]}
          forceMount
          onSelect={() => setPicked(CUSTOM)}
          className={`${itemClasses} items-center!`}
        >
          <Server className="size-4 shrink-0 text-fg-muted" aria-hidden="true" />
          <span className="min-w-0 flex-1">
            <span className="block font-medium text-fg">Any other address</span>{" "}
            <span className="block text-xs leading-relaxed text-fg-muted">
              A company that isn&apos;t here, or a server of your own
            </span>
          </span>
          <ChevronRight className="size-4 shrink-0 text-fg-muted" aria-hidden="true" />
        </Command.Item>
      </Command.List>
      {onBack ? (
        <div className="border-t border-line px-6 py-4">
          <Button size="sm" variant="ghost" className="-ml-2" onClick={onBack}>
            Back to the models
          </Button>
        </div>
      ) : null}
    </Command>
  );
}

/** What each of them asks for besides the key. */
const WHERE = {
  resource: {
    label: "The address of your resource",
    hint: "In Foundry, under Overview. Any address of the resource will do.",
    placeholder: "https://your-resource.openai.azure.com",
  },
  region: {
    label: "Region",
    hint: "The one your key was made in.",
    placeholder: "eu-north-1",
  },
  address: {
    label: "Address",
    hint: "The one its documentation gives for OpenAI's or Anthropic's format.",
    placeholder: "https://models.example.com/v1",
  },
} as const;

function PlaceForm({
  provider,
  onDone,
  onBack,
}: {
  /** None for an address of their own. */
  provider: ModelProvider | null;
  onDone: (connection: ModelConnection) => void;
  onBack: () => void;
}) {
  const id = useId();
  const connect = useConnectPlace();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<PlaceValues>({
    resolver: zodResolver(placeSchema(provider)),
    defaultValues: { key: "", place: "", name: "", speaks: "chat", header: "" },
  });
  const where = provider ? provider.needs && WHERE[provider.needs] : WHERE.address;

  async function submit(values: PlaceValues) {
    setFormError(null);
    try {
      const choices = await connect.mutateAsync({
        provider: provider?.id ?? CUSTOM,
        ...values,
      });
      // The newest comes last.
      onDone(choices.connections.at(-1)!);
    } catch (error) {
      setFormError(applyServerErrors(error, PLACE_FIELDS, setError));
    }
  }

  function field(name: keyof PlaceValues, hint?: string) {
    const error = errors[name]?.message;
    const fieldId = `${id}-${name}`;
    return {
      around: { id: fieldId, hint, error },
      control: {
        id: fieldId,
        ...register(name),
        ...describedBy(fieldId, { hint, error }),
      },
    };
  }
  const place = field("place", where?.hint);
  const key = field("key");
  const name = field("name");
  const speaks = field("speaks");
  const header = field("header", "Only when it isn't Authorization, or x-api-key with Anthropic's format.");

  return (
    <form onSubmit={handleSubmit(submit)} className="space-y-5 overflow-y-auto border-t border-line pt-5" noValidate>
      <div className="space-y-1.5">
        <h3 ref={takeFocus} tabIndex={-1} className="font-medium text-fg outline-none">
          {provider?.name ?? "Any other address"}
        </h3>
        <p className="text-sm leading-relaxed text-fg-muted">
          {provider ? (
            <>
              <a href={provider.keys_at} target="_blank" rel="noopener noreferrer" className={linkClasses}>
                Make a key there <span className="sr-only">(opens in a new tab)</span>
              </a>{" "}
              for Landswell, and give it a limit if you can. What it costs is between you and them, and so is what they
              do with your texts.
            </>
          ) : (
            "It has to speak one of the three formats that nearly everyone uses, and be open to the internet through https."
          )}
        </p>
      </div>
      {where ? (
        <Field label={where.label} {...place.around}>
          <Input autoComplete="off" spellCheck={false} placeholder={where.placeholder} {...place.control} />
        </Field>
      ) : null}
      <Field label="Key" optional={!provider} {...key.around}>
        <Input type="password" autoComplete="off" data-1p-ignore data-lpignore="true" {...key.control} />
      </Field>
      {provider ? null : (
        <>
          <div className="grid grid-cols-1 gap-x-4 gap-y-5 sm:grid-cols-2">
            <Field label="Format" {...speaks.around}>
              <Select {...speaks.control}>
                {Object.entries(FORMATS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="What to call it" optional {...name.around}>
              <Input autoComplete="off" placeholder="My server" {...name.control} />
            </Field>
          </div>
          <Fold label="The key goes in another header" className="text-sm">
            <Field label="Header" optional {...header.around}>
              <Input autoComplete="off" spellCheck={false} placeholder="X-Api-Key" {...header.control} />
            </Field>
          </Fold>
        </>
      )}
      <p className="text-xs leading-relaxed text-fg-muted">
        The key is locked before it&apos;s kept, and nobody gets to see it again, you included.
      </p>
      {formError ? <FieldError>{formError}</FieldError> : null}
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          {isSubmitting ? "Trying it" : "Connect"}
        </Button>
        <Button variant="ghost" onClick={onBack} disabled={isSubmitting}>
          Back
        </Button>
      </div>
    </form>
  );
}
