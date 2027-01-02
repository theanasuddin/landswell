import { Download, FileText } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { linkClasses, PublicFrame } from "@/components/public/frame";
import { TryIt } from "@/components/public/try-it";
import { JsonLd } from "@/components/seo/json-ld";
import { buttonClasses } from "@/components/ui/button-classes";
import type { Design } from "@/lib/api/client";
import { COLOURS, STYLES, TYPEFACES } from "@/lib/design";
import { AUTHOR, publicPage, SITE } from "@/lib/site";

const TITLE = "Free CV designs in LaTeX and PDF";
const ABOUT_IT =
  "Five one-column CV designs, each with an example as a PDF and as LaTeX. Every word in them can be read by software. Free to use, and you need no account.";

export const metadata: Metadata = publicPage("/cv-designs", `${TITLE} | Landswell`, ABOUT_IT);

/** What each style starts with in the app, and what it's good for. */
const MORE: Record<Design["style"], { typeface: string; suits: string }> = {
  classic: {
    typeface: "Latin Modern",
    suits: "Universities, public offices and anyone who'd rather not stand out by the look of the page.",
  },
  shoreline: {
    typeface: "Inter",
    suits: "Product companies and start-ups. The colour stays in the lines, so the text prints well in black and white.",
  },
  plain: {
    typeface: "Source Serif",
    suits: "CVs with more sentences than lists. Nothing on the page competes with the words.",
  },
  timeline: {
    typeface: "Source Sans",
    suits: "Careers that make the most sense in order. The dates stand out, and so would a gap.",
  },
  compact: {
    typeface: "IBM Plex Sans",
    suits: "Ten years or more that have to fit on two pages.",
  },
};

const PARTS = [
  {
    title: "One column",
    body: "The text runs from top to bottom in the order you'd read it aloud. When a program copies the words out of a page with two columns, lines from both can end up mixed.",
  },
  {
    title: "Real text",
    body: "You can search, select and copy every word, accents and ligatures included. What you can copy, hiring software can read.",
  },
  {
    title: "No photo, icons or bars",
    body: "A bar that says 80% of Python leaves everyone wondering what the other 20% is. Say what you built with it.",
  },
];

const typefaces = TYPEFACES.reduce((sum, { options }) => sum + options.length, 0);

function DesignInFull({ style: { value, label, about }, first }: { style: (typeof STYLES)[number]; first: boolean }) {
  const { typeface, suits } = MORE[value];
  const file = `/cv-designs/${label}-CV-example`;
  return (
    <section
      aria-labelledby={value}
      className="grid items-center gap-8 border-t border-line py-12 md:grid-cols-[1.1fr_1fr] md:gap-14 md:py-16"
    >
      <a
        href={`${file}.pdf`}
        className="block overflow-hidden rounded-lg bg-white shadow-md ring-1 ring-line transition-shadow hover:ring-hue/50"
      >
        {/* eslint-disable-next-line @next/next/no-img-element -- it's small, and already in the size it's shown at */}
        <img
          src={`/cv-designs/${value}.webp`}
          alt={`The CV of Mira Lind in the design ${label}. Opens the PDF.`}
          width={960}
          height={1358}
          loading={first ? "eager" : "lazy"}
          className="h-auto w-full"
        />
      </a>
      <div className="space-y-6">
        <div className="space-y-3">
          <h2 id={value} className="scroll-mt-8 text-2xl font-bold tracking-tight">
            {label}
          </h2>
          <p className="leading-relaxed text-fg-muted">{about}</p>
        </div>
        <dl className="space-y-3 text-sm leading-relaxed">
          <div>
            <dt className="text-fg-muted">Good for</dt>
            <dd>{suits}</dd>
          </div>
          <div>
            <dt className="text-fg-muted">Typeface</dt>
            <dd>{typeface}</dd>
          </div>
        </dl>
        <div className="flex flex-wrap gap-3">
          <a href={`${file}.pdf`} className={buttonClasses("secondary", "sm")}>
            <FileText aria-hidden="true" />
            <span>
              PDF<span className="sr-only"> in the design {label}</span>
            </span>
          </a>
          <a href={`${file}.tex`} download className={buttonClasses("secondary", "sm")}>
            <Download aria-hidden="true" />
            <span>
              LaTeX<span className="sr-only"> of the design {label}</span>
            </span>
          </a>
        </div>
      </div>
    </section>
  );
}

export default function CvDesignsPage() {
  return (
    <PublicFrame here="/cv-designs">
      <JsonLd
        data={{
          "@type": "CollectionPage",
          name: TITLE,
          description: ABOUT_IT,
          url: `${SITE}/cv-designs`,
          author: { "@type": "Person", ...AUTHOR },
          hasPart: STYLES.map(({ label, value, about }) => ({
            "@type": "CreativeWork",
            name: `${label} CV design`,
            description: about,
            image: `${SITE}/cv-designs/${value}.webp`,
            url: `${SITE}/cv-designs#${value}`,
            encoding: [
              { "@type": "MediaObject", encodingFormat: "application/pdf", contentUrl: `${SITE}/cv-designs/${label}-CV-example.pdf` },
              { "@type": "MediaObject", encodingFormat: "application/x-tex", contentUrl: `${SITE}/cv-designs/${label}-CV-example.tex` },
            ],
            isAccessibleForFree: true,
          })),
        }}
      />
      <div className="space-y-5 pb-12 pt-8">
        <h1 className="max-w-2xl text-3xl font-bold tracking-tight md:text-4xl">Five CV designs, free to take</h1>
        <p className="max-w-prose leading-relaxed text-fg-muted">
          These are the designs that Landswell sets CVs in. Each comes with an example as a PDF and
          as LaTeX, to use and change as you like. The person in them, Mira Lind, is made up.
        </p>
        <nav aria-label="The designs">
          <ul className="flex flex-wrap gap-2">
            {STYLES.map(({ value, label }) => (
              <li key={value}>
                <a href={`#${value}`} className={buttonClasses("secondary", "sm")}>
                  {label}
                </a>
              </li>
            ))}
          </ul>
        </nav>
      </div>

      {STYLES.map((style, index) => (
        <DesignInFull key={style.value} style={style} first={index === 0} />
      ))}

      <section aria-labelledby="in-common" className="space-y-8 border-t border-line py-12 md:py-16">
        <h2 id="in-common" className="text-2xl font-bold tracking-tight">
          What they have in common
        </h2>
        <ul className="grid gap-8 md:grid-cols-3">
          {PARTS.map(({ title, body }) => (
            <li key={title} className="space-y-2">
              <h3 className="font-semibold">{title}</h3>
              <p className="text-sm leading-relaxed text-fg-muted">{body}</p>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="your-own" className="grid gap-6 border-t border-line py-12 md:grid-cols-[1fr_1.6fr] md:gap-12">
        <h2 id="your-own" className="text-2xl font-bold tracking-tight">
          Making one your own
        </h2>
        <div className="max-w-prose space-y-4 leading-relaxed text-fg-muted">
          <p>
            Open the LaTeX file in any text editor and replace Mira&apos;s lines with yours. On{" "}
            <a href="https://www.overleaf.com" className={linkClasses}>
              Overleaf
            </a>{" "}
            you start a blank project, paste the file in and press Recompile. On your own computer,
            run it through pdfLaTeX.
          </p>
          <p>
            Typeface, sizes, margins and colour all stand at the top of the file.
          </p>
          <p>
            In Finland one or two pages are usual, with the newest job first. There&apos;s more in{" "}
            <Link href="/applying-in-finland#the-cv" className={linkClasses}>
              our guide to applying here
            </Link>
            .
          </p>
        </div>
      </section>

      <TryIt title="Or let Landswell set yours">
        <p>
          It reads the CV you have and sets it in any of these designs, with {typefaces} typefaces
          and {COLOURS.length} colours to choose from, for one job or for all of them. In the demo
          you can try it with Mira&apos;s.
        </p>
      </TryIt>
    </PublicFrame>
  );
}
