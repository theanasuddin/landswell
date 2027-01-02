import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { linkClasses, PublicFrame } from "@/components/public/frame";
import { type Chapter, Guide, Source } from "@/components/public/guide";
import { TryIt } from "@/components/public/try-it";
import { JsonLd } from "@/components/seo/json-ld";
import { readAskedFor } from "@/lib/api/numbers";
import { payRange, share } from "@/lib/asked-for";
import { AUTHOR, publicPage, SITE } from "@/lib/site";

const TITLE = "Applying for a job in Finland";
const ABOUT_IT =
  "What goes in the CV and the letter, how to name your pay, what employers may ask you, and where most jobs never get an ad. With a source for each claim.";
/** When somebody last opened every source. Whoever does it again changes the day. */
const CHECKED = { day: "2027-01-02", said: "2 January 2027" };

export const metadata: Metadata = publicPage("/applying-in-finland", `${TITLE} | Landswell`, ABOUT_IT);

/** How many of today's tech ads do without Finnish. Nothing when the API doesn't answer. */
async function WithoutFinnish() {
  const found = await readAskedFor();
  if (!found) return null;
  const { finnish, jobs } = found.all;
  return (
    <p>
      In tech it&apos;s easier. Of the {jobs} open tech jobs in Finland that Landswell reads right
      now, {share(finnish.not_asked, jobs)} don&apos;t ask for Finnish at all.{" "}
      <Link href="/skills" className={linkClasses}>
        See what they do ask for
      </Link>
      .
    </p>
  );
}

/** What today's tech ads say about pay. */
async function PayInAds() {
  const pay = (await readAskedFor())?.all.pay;
  if (!pay) return null;
  return (
    <p>
      The {pay.jobs} tech ads in Landswell that name their pay today offer {payRange(pay)} a month in
      the middle.{" "}
      <Link href="/skills" className={linkClasses}>
        The numbers for each kind of work
      </Link>{" "}
      are counted every hour.
    </p>
  );
}

const CHAPTERS: Chapter[] = [
  {
    id: "is-it-for-you",
    title: "Is it worth applying?",
    body: (
      <>
        <p>
          You don&apos;t need everything the ad lists. Job Market Finland, the state&apos;s own job
          service, says to{" "}
          <Source href="https://tyomarkkinatori.fi/en/news/tyonhaku-suomessa-viisi-vinkkia-kansainvaliselle-tyonhakijalle">
            apply when you meet at least half of it
          </Source>
          . What the ad calls a must counts for more than what it calls a plus.
        </p>
        <p>
          Nine in ten Finns can speak English, the same page says, but many jobs need some Finnish or
          Swedish. Ads don&apos;t always tell. An ad written only in Finnish is a hint, and so is a
          job with customers in Finland.
        </p>
        <Suspense>
          <WithoutFinnish />
        </Suspense>
        <p>
          If the ad names someone to call, do it{" "}
          <Source href="https://tyomarkkinatori.fi/en/personal-customers/information-about-working-life/search-for-work/tips-for-finding-a-job">
            only when you have a real question
          </Source>
          , one that the ad doesn&apos;t answer. And never pay anyone for a job or for arranging one.
          Job Market Finland warns about that as well.
        </p>
      </>
    ),
  },
  {
    id: "without-an-ad",
    title: "Jobs that never get an ad",
    body: (
      <>
        <p>
          In a survey by Sitra in 2015, with more than 5,000 people,{" "}
          <Source href="https://arkisto.sitra.fi/en/news/only-one-four-finns-finds-employment-applying-vacancy/">
            23% had got their job by answering an ad
          </Source>
          . About a fifth had written to the employer on their own, and another fifth were offered the
          job. The numbers are old by now, but engineers still hear the same from{" "}
          <Source href="https://www.tek.fi/en/news-blogs/hidden-jobs-what-are-they">their union, TEK</Source>.
        </p>
        <p>
          So write to employers you&apos;d like to work for even when they have nothing open. In
          Finnish it&apos;s an <i lang="fi">avoin hakemus</i>, an open application, and many
          career pages have a form for it. Say which work you want to do there, what you&apos;ve done
          that&apos;s close to it, and when you could talk.
        </p>
      </>
    ),
  },
  {
    id: "the-cv",
    title: "The CV",
    body: (
      <>
        <p>
          <Source href="https://infofinland.fi/work-and-enterprise/find-a-job-in-finland/job-application-and-cv">
            One or two pages
          </Source>
          , with the newest job and the newest studies first. Send it as a PDF, so that it looks the
          same everywhere.
        </p>
        <p>
          A photo is up to you, but look at the ad first. Some employers want to choose without
          knowing who you are, and ask for applications with no picture and nothing personal in them.
          No employer is allowed to ask about your family or your religion, so there&apos;s no need to
          write about either.
        </p>
        <p>
          References are optional too. Ask the person before you name them. An employer needs{" "}
          <Source href="https://tietosuoja.fi/en/faq-working-life">your consent to ask a former employer</Source>{" "}
          about you.
        </p>
        <p>
          If you want somewhere to start, here are{" "}
          <Link href="/cv-designs" className={linkClasses}>
            five designs with an example each
          </Link>
          .
        </p>
      </>
    ),
  },
  {
    id: "the-letter",
    title: "The letter",
    body: (
      <>
        <p>
          A little under a page, in the language of the ad, and new for every job. That&apos;s what{" "}
          <Source href="https://infofinland.fi/work-and-enterprise/find-a-job-in-finland/job-application-and-cv">
            InfoFinland advises
          </Source>
          , the public guide for people who move here. The letter says why you want
          this job and what you&apos;d bring to it. The CV has the rest.
        </p>
        <p>
          Write sentences. Job Market Finland{" "}
          <Source href="https://tyomarkkinatori.fi/en/personal-customers/information-about-working-life/search-for-work/tips-for-finding-a-job">
            advises against lists in a letter
          </Source>
          . One thing you did, with what came of it, says more than five adjectives about yourself.
        </p>
        <p>
          Some employers have a form with questions of their own instead. Answer those as carefully as
          you&apos;d write a letter, because then nobody gets to see one.
        </p>
      </>
    ),
  },
  {
    id: "pay",
    title: "Naming your pay",
    body: (
      <>
        <p>
          Forms and ads often ask for a <i lang="fi">palkkatoive</i>, the monthly pay you have in
          mind, before tax. Your field&apos;s collective agreement, if it has one, is the floor:{" "}
          <Source href="https://infofinland.fi/work-and-enterprise/find-a-job-in-finland/job-application-and-cv">
            nobody may pay you less than it says
          </Source>
          .
        </p>
        <p>
          Since 1 January 2027 you don&apos;t have to guess alone. Employers{" "}
          <Source href="https://www.silta.fi/en/news-and-blog/the-finnish-parliament-passed-the-pay-transparency-act">
            have to tell you the starting pay or its range
          </Source>{" "}
          in good time before you talk about it, and they may no longer ask what you earn now or earned
          before.
        </p>
        <p>
          For a comparison:{" "}
          <Source href="https://www.tek.fi/en/news-blogs/tek-median-salary-of-recent-masters-in-technology-graduates-hits-eur-4000-for-the-first-time-and-purchasing-power-is-growing-rapidly">
            TEK&apos;s members
          </Source>{" "}
          who finished a master&apos;s in technology in 2025 earned €4,000 a month in the middle. All
          of its members with a permanent job earned €5,915, as of October 2025.
        </p>
        <Suspense>
          <PayInAds />
        </Suspense>
      </>
    ),
  },
  {
    id: "state-and-cities",
    title: "Jobs with the state and cities",
    body: (
      <>
        <p>
          The state&apos;s jobs are on <Source href="https://valtiolle.fi/en/">Valtiolle.fi</Source>, and those
          of cities and wellbeing services counties on{" "}
          <Source href="https://kuntarekry.fi/en/">Kuntarekry</Source>.
        </p>
        <p>
          What you send to an authority{" "}
          <Source href="https://valtiolle.fi/en/applying/faqs/">is a public document as a rule</Source>, so
          anyone may ask to see it. You can ask them to keep your name to themselves, though the law
          may still oblige them to tell. Hiring often takes longer than in a company, and a few posts,
          such as judges, are only open to Finnish citizens. On Valtiolle.fi files have to be PDF or
          DOCX, with at most 2 MB each.
        </p>
      </>
    ),
  },
  {
    id: "the-interview",
    title: "The interview",
    body: (
      <>
        <p>
          It usually{" "}
          <Source href="https://tyomarkkinatori.fi/en/personal-customers/information-about-working-life/search-for-work/tips-for-finding-a-job">
            has three parts
          </Source>
          : who you are and what the job is, then why you want it and how you&apos;d fit in, and at the
          end practical things such as pay and the first day. Take your certificates along. You rarely
          have to send them before.
        </p>
        <p>
          An employer may only ask what matters for the work.{" "}
          <Source href="https://www.pam.fi/en/working-life/guide-to-working-life/changes-in-life/job-interview/rules-of-job-interviews/">
            Questions about your family, children, a pregnancy or whether you&apos;re married
          </Source>{" "}
          aren&apos;t allowed, even when you&apos;re told that the answer is voluntary. You don&apos;t
          have to answer any about religion or politics either. And nobody may look you up online
          without your consent.
        </p>
      </>
    ),
  },
  {
    id: "afterwards",
    title: "Afterwards",
    body: (
      <>
        <p>
          After a no,{" "}
          <Source href="https://tyomarkkinatori.fi/en/personal-customers/information-about-working-life/search-for-work/tips-for-finding-a-job">
            ask what decided it
          </Source>
          . You won&apos;t always hear back, but one honest answer can change your next ten
          applications.
        </p>
        <p>
          After a yes, read the contract before you sign. A{" "}
          <Source href="https://www.suomi.fi/citizen/work-unemployment-and-finances/rules-of-working-life/guide/employment-contract-and-wage-payment/employment-contract-and-trial-period">
            trial period
          </Source>{" "}
          has to be in it, or there is none. It can last six months at most, and no more than half of a
          job that ends on a set day.
        </p>
      </>
    ),
  },
  {
    id: "permits",
    title: "If you need a permit",
    body: (
      <>
        <p>
          Citizens of the EU can start right away and{" "}
          <Source href="https://migri.fi/en/eu-citizen">register when they stay for more than three months</Source>. Most
          others need a residence permit, and for that you need the job first.
        </p>
        <p>
          Software developers often qualify as{" "}
          <Source href="https://migri.fi/en/specialist">specialists</Source>, who can get a decision in
          about two weeks. How much you have to earn{" "}
          <Source href="https://migri.fi/working-in-finland/income-requirement">changes every year</Source>,
          so look at the Immigration Service&apos;s own page and not at a guide like this one.
        </p>
      </>
    ),
  },
];

export default function ApplyingInFinlandPage() {
  return (
    <PublicFrame here="/applying-in-finland">
      <JsonLd
        data={{
          "@type": "Article",
          headline: TITLE,
          description: ABOUT_IT,
          url: `${SITE}/applying-in-finland`,
          image: `${SITE}/applying-in-finland/opengraph-image.png`,
          inLanguage: "en",
          dateModified: CHECKED.day,
          author: { "@type": "Person", ...AUTHOR },
          articleSection: CHAPTERS.map(({ title }) => title),
        }}
      />
      <div className="space-y-4 pb-12 pt-8">
        <h1 className="max-w-2xl text-3xl font-bold tracking-tight md:text-4xl">{TITLE}</h1>
        <p className="max-w-prose leading-relaxed text-fg-muted">
          What to send, how to talk about pay, what nobody may ask you, and what comes after a yes or a
          no. Each claim links to where it comes from, mostly public offices and unions.
        </p>
        <p className="text-sm text-fg-muted">
          All sources read on <time dateTime={CHECKED.day}>{CHECKED.said}</time>. This is a guide and
          not legal advice.
        </p>
      </div>
      <Guide chapters={CHAPTERS} />
      <div className="pt-16">
        <TryIt title="Let Landswell do the legwork">
          <p>
            It reads the ads around the clock, tells you how each one fits your CV and whether
            you&apos;d need Finnish, and helps with the CV, the letter and the interview. You send
            everything yourself.
          </p>
        </TryIt>
      </div>
    </PublicFrame>
  );
}
