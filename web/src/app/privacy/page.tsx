import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

import { linkClasses, PublicFrame } from "@/components/public/frame";
import { AUTHOR, publicPage } from "@/lib/site";

const page = publicPage(
  "/privacy",
  "Privacy | Landswell",
  "What Landswell keeps about you, who gets to see it, and how to have it deleted.",
);
// It has no picture of its own, so it gets the one of the first page.
export const metadata: Metadata = { ...page, openGraph: { ...page.openGraph, images: "/opengraph-image.png" } };

const KEPT = [
  "Your email address, when you last had the app open, to the hour, and whether you've taken the tour.",
  "Where you're signed in: since when, with which browser and from which IP address, until you sign out there. If you've turned on a code from your phone, also the key your phone has, and a fingerprint of your spare code.",
  "Your CV files, the text in them, the profile you made from it, the versions of your CV, and which advice on it you turned down. People you name as references are part of that.",
  "The certificates, letters of reference and other documents you add, with the text in them, who they're from and what you've covered in them.",
  "The documents you make here, such as a list of references with the people on it, and how to reach them. No language model reads those.",
  "What you tell under \"More about you\".",
  "The jobs you want, the searches you keep, the jobs you saved or rated, and how well each opening fits you.",
  "The ads you added, with the people they name for questions. Nobody else sees them.",
  "Your applications, with their letters, answers, notes and dates.",
  "What you write about an employer, and the links and files you add about one. Nobody else sees them.",
  "The texts you gave us so that letters sound like you, and what you told us about how you write. We take email addresses, phone numbers and links out of them first.",
  "Your interviews: when and where they are, who you'll meet, your notes, and the answers you've practised.",
  "What your documents look like, and your signature if you add one. When you take it from a photo, we keep only the ink.",
  "What you asked the agent, what it did and what it answered.",
  "The emails we sent you, and the feedback you sent us, with the page you were on and your browser.",
  "How often a language model worked for you and which one it was, without what it was asked.",
  "The apps you've connected, such as Claude: when, what each may do and when it was last here.",
  "The models you've picked, and the keys to accounts of your own, if you add any. They're locked, and we never show them again.",
];

const HELPERS = [
  { name: "Supabase", place: "Ireland", does: "Holds the database, your files and your sign-in." },
  {
    name: "Vercel",
    place: "Ireland",
    does: "Runs the app, and holds our weekly copies, which are encrypted before they get there. Like every web host it sees your IP address, and its logs are gone after an hour.",
  },
  {
    name: "Groq",
    place: "United States",
    does: "Runs most of the language models. It's set to keep nothing of what we send.",
  },
  {
    name: "Cloudflare",
    place: "Worldwide",
    does: "Runs the other models, and drops the text once it has answered.",
  },
  {
    name: "Microsoft",
    place: "Worldwide",
    does: "Runs two models on Azure that step in when Groq is busy. It trains nothing with what we send. A filter looks for misuse, and a text that it flags may be kept in the EU and read by Microsoft's staff.",
  },
  {
    name: "OpenRouter",
    place: "United States",
    does: "Only if you connect your account there. It passes questions on to the model you've picked.",
  },
  {
    name: "A company you have a key for",
    place: "Your choice",
    does: "Only if you add the key. It answers the questions you pick it for.",
  },
  {
    name: "Tavily",
    place: "United States",
    does: "Searches the web for an employer. It gets the employer's name, and nothing about you.",
  },
  { name: "Gmail", place: "Worldwide", does: "Sends our emails and brings us your feedback, and holds a copy of each one." },
];

const SENTRY = {
  name: "Sentry",
  place: "Germany",
  does: "Hears about it when something breaks: which error it was, on what kind of page and in which browser. It isn't told who you are or what you wrote, and it doesn't keep your IP address.",
};

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-3">
      <h2 className="text-xl font-semibold tracking-tight text-fg">{title}</h2>
      {children}
    </section>
  );
}

function Author() {
  return (
    <a href={AUTHOR.url} className={linkClasses}>
      {AUTHOR.name}
    </a>
  );
}

/** Keep it true. It describes the whole app: whoever changes what we store, what a model gets to
 * see or who runs something for us changes this page too, and its date. */
export default function PrivacyPage() {
  return (
    <PublicFrame here="/privacy" width="text">
      <div className="space-y-10 pb-20 pt-8 leading-relaxed text-fg-muted">
        <div className="space-y-4">
          <h1 className="text-3xl font-bold tracking-tight text-fg md:text-4xl">Privacy</h1>
          <p>
            Landswell has to know a lot about you to be of any use. Here is what it keeps, who gets
            to see it, and how you get rid of it. Last changed on 2 January 2027.
          </p>
        </div>

        <Part title="Who runs it">
          <p>
            Landswell is a personal project, run by <Author /> in Finland. That&apos;s also who to
            write to with a question about your data.
          </p>
        </Part>

        <Part title="What we keep">
          <ul className="space-y-2.5">
            {KEPT.map((each) => (
              <li key={each} className="relative pl-5">
                <span className="absolute left-0 top-[0.6em] size-1.5 rounded-full bg-hue" aria-hidden="true" />
                {each}
              </li>
            ))}
          </ul>
          <p>
            There are no ads, no tracking and no statistics about visitors. The logo in our emails is
            one picture for everybody, so we can&apos;t tell who has opened one.
          </p>
        </Part>

        <Part title="What it's for">
          <p>
            To find jobs that fit you, say why they do and help you apply. The law calls that
            performing a contract (GDPR, article 6): you signed up for this, and it can&apos;t work
            without your data. We don&apos;t sell it, and nobody trains a model with it. Employers
            never see your scores.
          </p>
        </Part>

        <Part title="Who does some of the work for us">
          <dl className="divide-y divide-line border-y border-line text-sm">
            {(process.env.NEXT_PUBLIC_SENTRY_DSN ? [...HELPERS, SENTRY] : HELPERS).map(({ name, place, does }) => (
              <div key={name} className="grid gap-x-6 gap-y-1 py-3.5 sm:grid-cols-[11rem_1fr]">
                <dt>
                  <span className="font-medium text-fg">{name}</span>
                  <span className="block text-xs">{place}</span>
                </dt>
                <dd>{does}</dd>
              </div>
            ))}
          </dl>
        </Part>

        <Part title="What a language model gets to see">
          <p>
            To sort your CV into jobs, studies and skills, a model reads its text. We take out email
            addresses, phone numbers, links, birth dates and Finnish identity codes first. What
            stands under a heading such as Interests, References or Military service comes out as
            well. Your name stays in.
          </p>
          <p>
            Rules sort a certificate, a diploma or whatever else you add. Only when they can&apos;t tell what it
            is does a model read the first page or two, without your name and contact details. A file with a
            personal identity code in it never goes to a model, and neither does a scan, a photo or what looks
            like a letter of reference. The words in scans and photos are read on our own server.
          </p>
          <p>
            For everything after that, such as a letter, a match in words or a goal for the agent,
            it gets your experience, studies, skills and languages, the ad, and what you typed in
            yourself. The agent also sees how your applications stand. Your name, your contact details
            and the sections of your CV with a heading of your own stay with us.
          </p>
          <p>
            From &quot;More about you&quot; a letter gets one piece at most, when it has to do with the job. An
            answer to an employer&apos;s question gets those that the question is about, and the agent can read
            all of it. Sentences about pay, permits and your first day stay with us.
          </p>
          <p>
            For a letter in your own style, it also gets what rules noticed about how you write, and
            up to two short passages from your texts. The page &quot;How you write&quot; shows which
            ones, and you can pick others. The rest of those texts goes to no model.
          </p>
          <p>
            When you add an ad as a picture, a model copies the words out of it. A picture can show
            more than the ad, so look at it before you add it.
          </p>
          <p>
            When you practise for an interview, a model reads your answer. If you say it out loud,
            another one writes it down, and the recording is gone after that. No model gets the names
            of the people you&apos;ll meet, unless you write them to the agent yourself.
          </p>
          <p>
            You can pick a model through your own account at{" "}
            <a href="https://openrouter.ai/privacy" className={linkClasses}>
              OpenRouter
            </a>
            . It gets to see what the usual one would, and nothing more. We ask only companies there that keep
            nothing of a question and learn nothing from it. For that we go by what OpenRouter says about each. Your
            CV and the ads are still read by the usual ones.
          </p>
          <p>
            You can also add a key from another company, or the address of a server. We send it the same
            questions, and nothing else. What it keeps and whether it learns from a text is between you and that company, so
            look at its terms first.
          </p>
          <p>
            If you run a model on your own computer, the page you have open takes our questions to it. They wait on our
            server until it does, locked, and they&apos;re deleted when the answer is back. When your computer doesn&apos;t
            answer, one of the free models does, unless you&apos;ve switched off the companies that run them.
          </p>
          <p>
            If you connect Claude, ChatGPT or another app, it can look for jobs here and read what you have on your profile,
            under &quot;More about you&quot; and on your board, with your letters and answers. It also gets what we know about
            how you write and what you&apos;ve noted about an employer. What it reads goes to the company that runs it, by
            the terms you have with them. Your name, your contact details, your files, the lowest salary you name and the
            people you&apos;ll meet stay with us. You can disconnect it in the settings, and it gets nothing more from then on.
          </p>
          <p>
            The score of a job comes from fixed rules. No model has a say in it, and none is told the lowest
            salary you name.
          </p>
        </Part>

        <Part title="When you add an ad">
          <p>
            Landswell opens a link for you, so the site sees our server and not you. The button for your
            bookmarks bar and Share on your phone bring over what you have open there, and only when
            you press them. From a file or a picture we take the text and keep nothing else.
          </p>
        </Part>

        <Part title="When an agent reads up on an employer">
          <p>
            It looks for the employer&apos;s name on their own site, in the Finnish business register, on Wikipedia and
            in a web search. None of them hear who&apos;s asking or why. The notes it takes from public pages are for
            everyone here who looks at the same employer. They name no people, and they don&apos;t say who wanted them.
          </p>
          <p>
            What you write or add about an employer is for you alone, and so are the notes from it. Letters, answers,
            interview questions and the agent can use them, so the models behind those read them. We take email addresses and
            phone numbers out first, and sentences about pay, permits and your first day stay with us.
          </p>
        </Part>

        <Part title="When you write to an employer">
          <p>
            Landswell never sends an email to an employer. It opens the finished one in your own mail, and you send it
            there. A model that helps with the text doesn&apos;t hear whom it&apos;s for. The people you write down at an
            employer, with their addresses and your notes, are for you alone, and no model gets to see them.
          </p>
        </Part>

        <Part title="How long we keep it">
          <p>
            Until you delete it. You can delete a CV, a document, a chat or an application on its own, or
            your whole account under{" "}
            <Link href="/settings#data" className={linkClasses}>
              Settings
            </Link>
            . Then everything goes at once, and one last email tells you so. If you had connected OpenRouter, our
            key stays on its page there until you delete it, but nobody has it any more. Keys that you added yourself
            are gone from here, and they go on working wherever else you use them.
          </p>
          <p>
            In case something breaks, we copy the database once a week. The copies are encrypted, and we open one
            only to check that it works, or to bring Landswell back after a failure. Each is gone after five weeks, and
            with it whatever you&apos;ve deleted since. An account that&apos;s deleted stays deleted, also when we have to
            go back to a copy. The files you upload aren&apos;t in there, only the text in them.
          </p>
          <p>
            Two things stay: the number of calls to language models, which no longer says whose they
            were, and our own copy of the emails that went between us. Tell us, and we delete those
            too.
          </p>
          <p>A copy of the demo is deleted when you leave it, or after a day.</p>
        </Part>

        <Part title="Cookies">
          <p>
            One keeps you signed in, and another holds your place in the demo. Your browser also
            remembers whether you like it dark or light. None of them follow you to other sites, so
            we don&apos;t ask you about them.
          </p>
        </Part>

        <Part title="Your rights">
          <p>
            You can see, change, download and delete your data in the app. If you&apos;d like us to
            do it, or don&apos;t agree with how we use it, write to <Author />. You can also complain
            to the{" "}
            <a href="https://tietosuoja.fi/en" className={linkClasses}>
              Data Protection Ombudsman
            </a>{" "}
            in Finland.
          </p>
          <p>
            Did someone name you as a reference, or add a letter that you wrote for them, and you don&apos;t
            want to be here? Write to us too, and we take you out.
          </p>
        </Part>
      </div>
    </PublicFrame>
  );
}
