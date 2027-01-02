"use client";

import { useState, type ReactNode } from "react";

import { CopyButton } from "@/components/ui/copy-button";
import { Segmented } from "@/components/ui/segmented";
import { useClientValue } from "@/components/ui/use-client-value";
import type { InTheWay } from "@/lib/local-models";

type System = "windows" | "mac" | "linux";

const SYSTEMS: { value: System; label: string }[] = [
  { value: "windows", label: "Windows" },
  { value: "mac", label: "Mac" },
  { value: "linux", label: "Linux" },
];

function theirSystem(): System {
  const { userAgent } = navigator;
  return /Windows/.test(userAgent) ? "windows" : /Mac OS/.test(userAgent) ? "mac" : "linux";
}

/** Why the page didn't get to a program on this computer, and what to do about it. */
export function InTheWayNote({ what, provider, name }: { what: InTheWay; provider: string; name: string }) {
  return (
    <div role="alert" className="space-y-3 rounded-xl bg-fill p-4 text-sm leading-relaxed text-fg-muted">
      {what === "shut" ? <LetUsIn provider={provider} name={name} /> : <p>{WHAT_TO_DO[what](provider, name)}</p>}
    </div>
  );
}

const WHAT_TO_DO: Record<Exclude<InTheWay, "shut">, (provider: string, name: string) => ReactNode> = {
  not_running: (provider, name) => (
    <>
      <Said>Nothing answers at this address.</Said>{" "}
      {provider === "lmstudio"
        ? "Open LM Studio, go to Developer and start the server there."
        : `Is ${name} running on this computer? If it is, look at the number after the colon.`}
    </>
  ),
  blocked: () => (
    <>
      <Said>Your browser doesn&apos;t let this page reach programs on your computer.</Said> Press the icon left of the
      address at the top, allow it there, and try again.
    </>
  ),
  unsupported: () => (
    <>
      <Said>Safari doesn&apos;t let web pages reach programs on your computer.</Said> Chrome, Edge and Firefox do, so
      open Landswell in one of them for this.
    </>
  ),
  not_an_address: () => (
    <>
      <Said>That isn&apos;t on this computer.</Said> An address here looks like http://localhost:11434. For a server
      somewhere else, go back and pick &quot;Any other address&quot;.
    </>
  ),
};

function Said({ children }: { children: ReactNode }) {
  return <span className="text-fg">{children}</span>;
}

function LetUsIn({ provider, name }: { provider: string; name: string }) {
  const site = useClientValue(() => window.location.origin, "");
  if (provider === "lmstudio") {
    return (
      <p>
        <Said>LM Studio is running, but it doesn&apos;t let web pages in yet.</Said> Go to Developer there, open the
        server&apos;s settings and switch on &quot;Enable CORS&quot;. Then try again.
      </p>
    );
  }
  if (provider !== "ollama-here") {
    return (
      <>
        <p>
          <Said>{name} is running, but it doesn&apos;t let this page in yet.</Said> Look for &quot;CORS&quot; or
          &quot;allowed origins&quot; in its settings, and add this address:
        </p>
        <Line text={site} />
      </>
    );
  }
  return <OllamaSteps site={site} />;
}

function OllamaSteps({ site }: { site: string }) {
  const theirs = useClientValue<System>(theirSystem, "windows");
  const [picked, setPicked] = useState<System | null>(null);
  const system = picked ?? theirs;
  return (
    <>
      <p>
        <Said>Ollama is running, but it doesn&apos;t let this page in yet.</Said> You only have to tell it once.
      </p>
      <Segmented name="system" label="Your computer" options={SYSTEMS} value={system} onChange={setPicked} />
      {system === "windows" ? (
        <Steps>
          <li>
            Open the Terminal app and run this:
            <Line text={`setx OLLAMA_ORIGINS "${site}"`} />
          </li>
          <ContextLength />
          <li>Quit Ollama with its icon at the bottom right, and start it again.</li>
        </Steps>
      ) : system === "mac" ? (
        <Steps>
          <li>
            Open the Terminal app and run this:
            <Line text={`launchctl setenv OLLAMA_ORIGINS "${site}"`} />
          </li>
          <ContextLength />
          <li>Quit Ollama in the menu bar, and open it again.</li>
        </Steps>
      ) : (
        <Steps>
          <li>
            Run <code className="font-mono text-xs text-fg">sudo systemctl edit ollama</code> and add these lines:
            <Line
              text={`[Service]\nEnvironment="OLLAMA_ORIGINS=${site}"\nEnvironment="OLLAMA_CONTEXT_LENGTH=${CONTEXT}"`}
            />
          </li>
          <li>
            Start it again with <code className="font-mono text-xs text-fg">sudo systemctl restart ollama</code>.
          </li>
        </Steps>
      )}
    </>
  );
}

/** Ollama reads 4,096 tokens at once on most computers, and drops the beginning of anything longer. */
const CONTEXT = 16_384;

function ContextLength() {
  return <li>In the settings of Ollama, raise the context length to 16k or more. Our questions are long.</li>;
}

function Steps({ children }: { children: ReactNode }) {
  return <ol className="list-decimal space-y-3 pl-5 marker:text-fg-muted">{children}</ol>;
}

function Line({ text }: { text: string }) {
  return (
    <div className="mt-2 flex flex-col items-start gap-2 sm:flex-row">
      <pre className="w-full min-w-0 sm:w-auto sm:flex-1 whitespace-pre-wrap rounded-lg bg-surface px-3 py-2 font-mono text-xs leading-relaxed text-fg ring-1 ring-line [overflow-wrap:anywhere]">
        {text}
      </pre>
      <CopyButton text={text} />
    </div>
  );
}
