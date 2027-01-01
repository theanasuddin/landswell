import type { Contact, EmailPurpose, Person, SourceLine } from "@/lib/api/client";

type Kind = {
  value: EmailPurpose;
  /** What it's called in a list. */
  label: string;
  /** What someone writes down for it, and an example. Left out when there's nothing to add. */
  words?: { label: string; like?: string; needed?: boolean };
};

export const PURPOSES: Kind[] = [
  {
    value: "question",
    label: "A question first",
    words: { label: "What would you like to know?", like: "Could I start in March?", needed: true },
  },
  {
    value: "application",
    label: "Your application",
    words: { label: "Something that belongs in the email", like: "I could come by any day next week." },
  },
  {
    value: "note",
    label: "A note after applying",
    words: { label: "What should they know about you?", like: "I met two of you at a meetup in Tampere." },
  },
  {
    value: "follow_up",
    label: "A follow-up",
    words: { label: "Anything new since you applied?", like: "I've finished my thesis." },
  },
  { value: "invitation", label: "Answer an invitation" },
  {
    value: "thanks",
    label: "A thank-you",
    words: { label: "Something you talked about", like: "how you plan the routes" },
  },
  { value: "feedback", label: "Ask what decided it" },
  {
    value: "withdraw",
    label: "Take your application back",
    words: { label: "Why, if you'd like to say", like: "I've accepted another job." },
  },
  {
    value: "other",
    label: "Something else",
    words: { label: "What would you like to tell them?", like: "My phone number has changed.", needed: true },
  },
];

const KINDS = new Map(PURPOSES.map((kind) => [kind.value, kind]));

export const kindOf = (purpose: EmailPurpose): Kind => KINDS.get(purpose)!;

/** A purpose from an address, when it is one. */
export function asPurpose(said: string | null): EmailPurpose | null {
  return KINDS.has(said as EmailPurpose) ? (said as EmailPurpose) : null;
}

/** Just who someone is, without where we know them from. */
export const contactOf = ({ name, role, email, phone }: Person): Contact => ({ name, role, email, phone });

/** "Neea Turunen", or the address when there's no name. */
export const calledOf = ({ name, email }: Pick<Contact, "name" | "email">): string => name ?? email ?? "";

/** What's known about someone besides the name: "team lead, neea@kaarnavene.example". */
export function aboutPerson({ name, role, email }: Pick<Contact, "name" | "role" | "email">): string {
  return [role, name ? email : null].filter(Boolean).join(", ");
}

/** Where a name is from, for those that someone hasn't written down themselves. */
export function whereFrom({ source, takes_applications: takes }: Pick<Person, "source" | "takes_applications">): string | null {
  if (takes) return "The ad wants applications here";
  return { own: null, ad: "Named in the ad", interview: "From an interview" }[source];
}

export function isSamePerson(one: Contact | null, other: Contact | null): boolean {
  if (!one || !other) return one === other;
  return one.name === other.name && one.email === other.email;
}

/** A line about how far the application is, which an email rests on. */
export const hasHappened = ({ where }: SourceLine): boolean => where === "So far";

// The person's own mail

export type MailApp = "gmail" | "outlook" | "program";

export const MAIL_APPS: { value: MailApp; label: string }[] = [
  { value: "gmail", label: "Gmail" },
  { value: "outlook", label: "Outlook" },
  { value: "program", label: "your mail program" },
];

const OUTLOOK = /@(?:outlook|hotmail|live|msn)\./i;

/** What someone probably uses, by their address. */
export function likelyMail(address: string | null | undefined): MailApp {
  if (/@(?:gmail|googlemail)\./i.test(address ?? "")) return "gmail";
  return OUTLOOK.test(address ?? "") ? "outlook" : "program";
}

/** An address that opens the finished email in the person's own mail, where they send it. */
export function composeHref(
  app: MailApp,
  { to, subject, body, from }: { to: string | null; subject: string; body: string; from?: string | null },
): string {
  const said = (parts: Record<string, string>) =>
    Object.entries(parts)
      .filter(([, value]) => value)
      .map(([name, value]) => `${name}=${encodeURIComponent(value)}`)
      .join("&");
  if (app === "gmail") {
    return `https://mail.google.com/mail/?${said({ view: "cm", fs: "1", to: to ?? "", su: subject, body })}`;
  }
  if (app === "outlook") {
    // Addresses from Microsoft live in another place than those of a school or an employer.
    const host = OUTLOOK.test(from ?? "") ? "outlook.live.com/mail/0" : "outlook.office.com/mail";
    return `https://${host}/deeplink/compose?${said({ to: to ?? "", subject, body })}`;
  }
  // Mail programs want both characters for a new line.
  return `mailto:${encodeURIComponent(to ?? "").replaceAll("%40", "@")}?${said({ subject, body: body.replaceAll("\n", "\r\n") })}`;
}
