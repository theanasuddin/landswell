"use client";

import { CircleAlert, LoaderCircle, Mail, MailCheck } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { GitHubMark } from "@/components/brand/github-mark";
import { CodeInput } from "@/components/sign-in/code-input";
import { Button } from "@/components/ui/button";
import { describedBy, Field, Input } from "@/components/ui/field";
import { endDemo } from "@/lib/demo";
import { publicEnv } from "@/lib/env";
import { codePath, safeNextPath, wantsACode } from "@/lib/redirect";
import { getSupabase } from "@/lib/supabase/client";

const LINK_ERRORS: Record<string, string> = {
  link_expired: "That sign-in link has expired or was already used. Ask for a new one below.",
  invite_expired:
    "The link in your invite has expired or was already used. Type the email address it went to, and you get a new one.",
  other_browser:
    "That link was opened in a different browser from the one you asked for it in. Ask for a new link here, or open it in the browser you used before.",
  sign_in_failed: "We couldn't sign you in. Try again, or ask for a new link.",
};

const ENDED: Record<string, string> = {
  expired: "Your session ended. Sign in again to carry on.",
  signed_out: "You were signed out from another device. Sign in again to carry on.",
};

// Supabase can be set to longer ones.
const SHORTEST_CODE = 6;
const NOT_SENT = "We couldn't send the link just now. Try again in a minute.";

type Status =
  | { kind: "idle" }
  | { kind: "sending" }
  | { kind: "sent"; email: string }
  | { kind: "error"; message: string };

function looksLikeEmail(value: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
}

function confirmUrl(next: string): string {
  return `${window.location.origin}/auth/confirm?next=${encodeURIComponent(next)}`;
}

/** Asks Supabase for a link, and tells what went wrong. */
async function askForLink(email: string, next: string) {
  const { error } = await getSupabase().auth.signInWithOtp({
    email,
    options: { shouldCreateUser: false, emailRedirectTo: confirmUrl(next) },
  });
  return error;
}

/** For where the button in the email opens another browser than this one, such as on an iPhone, when
 * Landswell is on the home screen. */
function EmailCode({ email, next }: { email: string; next: string }) {
  const [code, setCode] = useState("");
  const [state, setState] = useState<{ busy: boolean; problem?: string }>({ busy: false });

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setState({ busy: true });
    const { data, error } = await getSupabase().auth.verifyOtp({ email, token: code, type: "email" });
    if (error) {
      const problem =
        error.status === 429
          ? "That was a lot of tries. Wait a minute, then try again."
          : error.code === "otp_expired"
            ? "That code is wrong, too old or already used. Take the one from the newest email."
            : "We couldn't check the code just now. Try again in a minute.";
      setState({ busy: false, problem });
      return;
    }
    // Someone who looked around in the demo before is in their own account from here on.
    endDemo();
    window.location.assign(wantsACode(data.user?.factors) ? codePath(next) : next);
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <Field id="email-code" label="Code from the email" error={state.problem}>
        <CodeInput
          id="email-code"
          disabled={state.busy}
          // As long as the one in the email.
          placeholder="12345678"
          onCode={setCode}
          {...describedBy("email-code", { error: state.problem })}
        />
      </Field>
      <Button type="submit" className="w-full" disabled={state.busy || code.length < SHORTEST_CODE}>
        {state.busy ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
        {state.busy ? "Checking it" : "Sign in"}
      </Button>
    </form>
  );
}

export function SignInForm() {
  const params = useSearchParams();
  const next = safeNextPath(params.get("next"));
  const linkError = LINK_ERRORS[params.get("error") ?? ""];
  const ended = ENDED[params.get("reason") ?? ""];

  const [email, setEmail] = useState("");
  const [fieldError, setFieldError] = useState<string>();
  const [status, setStatus] = useState<Status>({ kind: "idle" });

  async function sendLink(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const address = email.trim();
    if (!looksLikeEmail(address)) {
      setFieldError("Enter an email address, like name@example.com.");
      return;
    }
    setFieldError(undefined);
    setStatus({ kind: "sending" });

    let error = await askForLink(address, next);
    if (error?.code === "signup_disabled") {
      // They were invited and never came in. Supabase takes that for someone who wants to sign up.
      try {
        // Most people who sign in don't need it, so the page doesn't carry it along.
        const { renewInvitation } = await import("@/lib/api/invitations");
        await renewInvitation(address);
      } catch {
        setStatus({ kind: "error", message: NOT_SENT });
        return;
      }
      error = await askForLink(address, next);
      if (error?.code === "signup_disabled") {
        setStatus({ kind: "error", message: "We couldn't renew your invite. Ask the person who invited you for a new one." });
        return;
      }
    }

    if (!error) {
      setStatus({ kind: "sent", email: address });
      return;
    }
    if (error.status === 429 || error.code?.startsWith("over_")) {
      setStatus({ kind: "error", message: "Too many sign-in emails in a short time. Wait a minute, then try again." });
      return;
    }
    if (error.code === "email_address_invalid") {
      setStatus({ kind: "idle" });
      setFieldError("That email address doesn't look right. Check it and try again.");
      return;
    }
    if (error.code === "otp_disabled" || error.status === 422) {
      // No account for this address. Answer as if we sent a link, so the form can't be
      // used to find out who has an invite.
      setStatus({ kind: "sent", email: address });
      return;
    }
    setStatus({ kind: "error", message: NOT_SENT });
  }

  async function signInWithGitHub() {
    setStatus({ kind: "sending" });
    const { error } = await getSupabase().auth.signInWithOAuth({
      provider: "github",
      options: { redirectTo: confirmUrl(next) },
    });
    if (error) setStatus({ kind: "error", message: "GitHub sign-in isn't working right now. Use your email instead." });
  }

  if (status.kind === "sent") {
    return (
      <div className="mt-6 space-y-4">
        <div className="flex items-start gap-3 rounded-lg bg-fill p-4 ring-1 ring-line" role="status">
          <MailCheck className="mt-0.5 size-5 shrink-0 text-success" aria-hidden="true" />
          <div className="space-y-1 text-sm">
            <p className="font-medium text-fg">Check your inbox</p>
            <p className="leading-relaxed text-fg-muted">
              If <span className="font-medium text-fg">{status.email}</span> has an invite, a sign-in email
              is on its way. Press the button in it, or type its code here.
            </p>
          </div>
        </div>
        <EmailCode email={status.email} next={next} />
        <p className="text-xs leading-relaxed text-fg-muted">
          Nothing after five minutes? Look in your spam folder, check the address above, or ask
          the person who invited you.
        </p>
        <Button variant="ghost" size="sm" className="-ml-3" onClick={() => setStatus({ kind: "idle" })}>
          Use a different email
        </Button>
      </div>
    );
  }

  const notice = status.kind === "error" ? status.message : (linkError ?? ended ?? null);
  const sending = status.kind === "sending";

  return (
    <div className="mt-6 space-y-5">
      {notice ? (
        <p className="flex items-start gap-2 rounded-lg bg-fill p-3 text-sm text-fg ring-1 ring-line" role="alert">
          <CircleAlert className="mt-0.5 size-4 shrink-0 text-accent-text" aria-hidden="true" />
          <span>{notice}</span>
        </p>
      ) : null}

      <form onSubmit={sendLink} noValidate className="space-y-4">
        <Field id="email" label="Email" error={fieldError}>
          <Input
            id="email"
            type="email"
            name="email"
            autoComplete="email"
            inputMode="email"
            placeholder="name@example.com"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
            {...describedBy("email", { error: fieldError })}
          />
        </Field>
        <Button type="submit" className="w-full" disabled={sending}>
          <Mail aria-hidden="true" />
          {sending ? "Sending..." : "Email me a sign-in link"}
        </Button>
      </form>

      {publicEnv().githubSignIn ? (
        <>
          <div className="flex items-center gap-3 text-xs text-fg-muted">
            <span className="h-px flex-1 bg-line" />
            or
            <span className="h-px flex-1 bg-line" />
          </div>
          <Button variant="secondary" className="w-full" onClick={signInWithGitHub} disabled={sending}>
            <GitHubMark />
            Continue with GitHub
          </Button>
        </>
      ) : null}
    </div>
  );
}
