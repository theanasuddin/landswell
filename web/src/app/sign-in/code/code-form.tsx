"use client";

import { LoaderCircle } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { type FormEvent, useState } from "react";

import { CodeInput } from "@/components/sign-in/code-input";
import { Button } from "@/components/ui/button";
import { describedBy, Field, Input } from "@/components/ui/field";
import { messageOf } from "@/lib/api/errors";
import { signOut } from "@/lib/auth";
import { safeNextPath } from "@/lib/redirect";
import { enterWithSpareCode, typeCode } from "@/lib/second-step";

const DIGITS = 6;

export function CodeForm() {
  const next = safeNextPath(useSearchParams().get("next"));
  const [lost, setLost] = useState(false);
  return lost ? <SpareCode next={next} onBack={() => setLost(false)} /> : <PhoneCode next={next} onLost={() => setLost(true)} />;
}

/** Tries a code and goes on to the page they wanted, or says what was wrong with it. */
function useTry(next: string) {
  const [state, setState] = useState<{ busy: boolean; problem?: string }>({ busy: false });
  const attempt = async (enter: () => Promise<void>) => {
    setState({ busy: true });
    try {
      await enter();
      // A full page load, so that nothing of an earlier try is left. It stays busy until then.
      window.location.assign(next);
    } catch (error) {
      setState({ busy: false, problem: messageOf(error) });
    }
  };
  return { ...state, attempt };
}

function PhoneCode({ next, onLost }: { next: string; onLost: () => void }) {
  const [code, setCode] = useState("");
  const { busy, problem, attempt } = useTry(next);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (code.length === DIGITS) void attempt(() => typeCode(code));
  }

  return (
    <div className="mt-6 space-y-6">
      <form onSubmit={submit} className="space-y-4">
        <Field id="code" label="Code from your phone" error={problem}>
          <CodeInput id="code" autoFocus disabled={busy} onCode={setCode} {...describedBy("code", { error: problem })} />
        </Field>
        <Button type="submit" className="w-full" disabled={busy || code.length !== DIGITS}>
          {busy ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          {busy ? "Checking it" : "Sign in"}
        </Button>
      </form>
      <div className="flex flex-wrap justify-between gap-x-4 gap-y-2 border-t border-line pt-4">
        <Button variant="ghost" size="sm" className="-ml-3" onClick={onLost}>
          I don&apos;t have my phone
        </Button>
        <Button variant="ghost" size="sm" className="-mr-3" onClick={() => void signOut()}>
          Sign out
        </Button>
      </div>
    </div>
  );
}

function SpareCode({ next, onBack }: { next: string; onBack: () => void }) {
  const [code, setCode] = useState("");
  const { busy, problem, attempt } = useTry(next);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (code.trim()) void attempt(() => enterWithSpareCode(code));
  }

  return (
    <div className="mt-6 space-y-6">
      <form onSubmit={submit} className="space-y-4">
        <Field
          id="spare"
          label="Your spare code"
          hint="Sixteen letters and digits that you got when you turned this on. It works once, turns the second step off, and signs you out on all other devices."
          error={problem}
        >
          <Input
            id="spare"
            autoFocus
            autoComplete="off"
            autoCapitalize="characters"
            autoCorrect="off"
            spellCheck={false}
            placeholder="ABCD-EFGH-JKMN-PQRS"
            maxLength={40}
            disabled={busy}
            value={code}
            onChange={(event) => setCode(event.target.value)}
            className="font-mono uppercase placeholder:normal-case"
            {...describedBy("spare", { hint: true, error: problem })}
          />
        </Field>
        <Button type="submit" className="w-full" disabled={busy || !code.trim()}>
          {busy ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          {busy ? "Checking it" : "Sign in without the phone"}
        </Button>
      </form>
      <div className="space-y-3 border-t border-line pt-4">
        <p className="text-xs leading-relaxed text-fg-muted">
          No spare code either? Answer one of the emails you got from Landswell, and we help you back in.
        </p>
        <Button variant="ghost" size="sm" className="-ml-3" onClick={onBack} disabled={busy}>
          Back to the code
        </Button>
      </div>
    </div>
  );
}
