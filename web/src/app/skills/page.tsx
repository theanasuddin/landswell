import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { AskedForNow } from "@/components/public/asked-for";
import { linkClasses, PublicFrame } from "@/components/public/frame";
import { TryIt } from "@/components/public/try-it";
import { JsonLd } from "@/components/seo/json-ld";
import { readAskedFor } from "@/lib/api/numbers";
import { AUTHOR, publicPage, SITE } from "@/lib/site";

const TITLE = "What tech jobs in Finland ask for right now";
const ABOUT_IT =
  "The skills that open software, data and AI jobs in Finland ask for most, how many need Finnish, and what they pay. Counted from the ads themselves, every hour.";

export const metadata: Metadata = publicPage("/skills", `${TITLE} | Landswell`, ABOUT_IT);

/** The numbers of this hour, or a word about why there are none. */
async function Now() {
  const found = await readAskedFor();
  if (!found) {
    return (
      <p className="rounded-xl bg-surface p-6 text-fg-muted shadow-sm ring-1 ring-line">
        The ads are being counted again. Come back in a few minutes.
      </p>
    );
  }
  return (
    <>
      <JsonLd
        data={{
          "@type": "Dataset",
          name: "Skills, Finnish and pay in Finland's open tech jobs",
          description: ABOUT_IT,
          url: `${SITE}/skills`,
          dateModified: found.counted_at,
          creator: { "@type": "Person", ...AUTHOR },
          isAccessibleForFree: true,
          spatialCoverage: "Finland",
          variableMeasured: ["Share of ads that ask for a skill", "Share of ads that need Finnish", "Monthly pay in euros"],
        }}
      />
      <AskedForNow found={found} />
    </>
  );
}

export default function SkillsPage() {
  return (
    <PublicFrame here="/skills">
      <div className="space-y-4 pb-10 pt-8">
        <h1 className="max-w-2xl text-3xl font-bold tracking-tight md:text-4xl">{TITLE}</h1>
        <p className="max-w-prose leading-relaxed text-fg-muted">
          Landswell reads the ads of employers and job sites around the clock. Here is what the open
          software, data and AI jobs in Finland want from you, and what they say about Finnish and
          about pay.
        </p>
      </div>
      <Suspense fallback={<div className="h-dvh animate-pulse rounded-xl bg-line/40" aria-hidden="true" />}>
        <Now />
      </Suspense>

      <section aria-labelledby="how-its-counted" className="grid grid-cols-1 gap-6 border-t border-line py-10 md:grid-cols-[1fr_1.6fr] md:gap-12">
        <h2 id="how-its-counted" className="text-2xl font-bold tracking-tight">
          How it&apos;s counted
        </h2>
        <div className="max-w-prose space-y-4 leading-relaxed text-fg-muted">
          <p>
            Every ad is read by rules that know some 1,200 skills by all their names, so
            &quot;Postgres&quot; and &quot;PostgreSQL&quot; are one. A job that stands in several
            places counts once. One that belongs to two kinds of work, such as a machine learning
            job in the cloud, counts in both.
          </p>
          <p>
            A skill is here once three employers ask for it, and a kind of work once it has 15 open
            jobs at five employers. Otherwise one large company could make anything look common.
          </p>
          <p>
            Pay comes from the ads that name it in euros by the month or by the year. You see the
            middle of the lowest sums they name, and the middle of the highest.
          </p>
          <p>
            These are the employers and sites that Landswell reads, and not all of Finland. Many
            jobs{" "}
            <Link href="/applying-in-finland#without-an-ad" className={linkClasses}>
              never get an ad
            </Link>
            .
          </p>
        </div>
      </section>

      <TryIt title="See it against your own CV">
        <p>
          With your CV, Landswell tells you which of these skills you have, which one more would
          open the most doors, and which jobs are worth an application. The demo shows it with the
          CV of Mira, a made-up developer.
        </p>
      </TryIt>
    </PublicFrame>
  );
}
