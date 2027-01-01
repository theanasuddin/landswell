"use client";

import { ArrowLeft, LoaderCircle } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useId, useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { describedBy, Field, Input } from "@/components/ui/field";
import { PageHeader } from "@/components/ui/page-header";
import { Problem } from "@/components/ui/problem";
import { countOf } from "@/lib/agent";
import { useCompanies } from "@/lib/api/companies";
import { useBeginOpenApplication } from "@/lib/api/unasked";
import { asInput, NO_WISH } from "@/lib/unasked";

import { WishFields } from "./wish-fields";

/** A new open application: whom it goes to, and what someone would like to do there. */
export function BeginView() {
  const id = useId();
  const router = useRouter();
  const begin = useBeginOpenApplication();
  const { data: companies } = useCompanies();
  const [company, setCompany] = useState(useSearchParams().get("to") ?? "");
  const [wish, setWish] = useState(NO_WISH);
  const [tried, setTried] = useState(false);

  const named = company.trim();
  const known = companies?.find(({ name }) => name.toLowerCase() === named.toLowerCase());
  const nobody = tried && !named ? "Say which employer" : undefined;
  const hint = "Pick one that Landswell knows, or write any other.";
  const busy = begin.isPending || begin.isSuccess;

  function submit(event: FormEvent) {
    event.preventDefault();
    setTried(true);
    const body = asInput(wish);
    if (!named || !body || busy) return;
    begin.mutate({ ...body, company: named }, { onSuccess: (application) => router.push(`/applications/${application.id}`) });
  }

  return (
    <div className="space-y-6">
      <Link
        href="/applications"
        className="inline-flex items-center gap-1.5 text-sm text-fg-muted transition-colors hover:text-fg"
      >
        <ArrowLeft className="size-4" aria-hidden="true" />
        Back to your board
      </Link>
      <PageHeader
        title="Open application"
        description="Write to an employer that hasn't advertised the job you'd like. It goes on your board with a CV, a letter and an email, like any other application."
      />
      <Card>
        <form onSubmit={submit} noValidate className="grid grid-cols-1 gap-6">
          <Field id={`${id}-company`} label="Employer" hint={hint} error={nobody}>
            <Input
              id={`${id}-company`}
              list={`${id}-companies`}
              value={company}
              maxLength={120}
              autoComplete="off"
              placeholder="Who would you like to work for?"
              onChange={(event) => setCompany(event.target.value)}
              {...describedBy(`${id}-company`, { hint, error: nobody })}
            />
            <datalist id={`${id}-companies`}>
              {companies?.map(({ id, name }) => <option key={id} value={name} />)}
            </datalist>
          </Field>
          {known?.open_jobs ? (
            <p role="status" className="-mt-3 text-sm leading-relaxed text-fg-muted">
              They have{" "}
              <Link
                href={`/jobs?${new URLSearchParams({ company: known.slug })}`}
                className="font-medium text-accent-text underline-offset-4 hover:underline"
              >
                {countOf(known.open_jobs, "open job")}
              </Link>{" "}
              here. If one of them fits, apply for that one first.
            </p>
          ) : null}
          <WishFields id={id} wish={wish} missing={tried && !wish.role} onChange={setWish} />
          <Problem error={begin.error} />
          <div>
            <Button type="submit" disabled={busy}>
              {busy ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
              Put it on your board
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
}
