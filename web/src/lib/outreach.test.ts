import { describe, expect, it } from "vitest";

import { aboutPerson, asPurpose, calledOf, composeHref, isSamePerson, likelyMail, whereFrom } from "./outreach";

const neea = { name: "Neea Turunen", role: "team lead", email: "neea@kaarnavene.example", phone: null };

describe("people", () => {
  it("are called by their name, or by their address", () => {
    expect(calledOf(neea)).toBe("Neea Turunen");
    expect(aboutPerson(neea)).toBe("team lead, neea@kaarnavene.example");
    const jobs = { name: null, role: null, email: "jobs@kaarnavene.example", phone: null };
    expect([calledOf(jobs), aboutPerson(jobs)]).toEqual(["jobs@kaarnavene.example", ""]);
  });

  it("say where they're from", () => {
    expect(whereFrom({ source: "own", takes_applications: false })).toBeNull();
    expect(whereFrom({ source: "ad", takes_applications: false })).toBe("Named in the ad");
    expect(whereFrom({ source: "ad", takes_applications: true })).toBe("The ad wants applications here");
  });

  it("are the same with the same name and address", () => {
    expect(isSamePerson(neea, { ...neea, role: null })).toBe(true);
    expect(isSamePerson(neea, { ...neea, email: null })).toBe(false);
    expect(isSamePerson(neea, null)).toBe(false);
    expect(isSamePerson(null, null)).toBe(true);
  });
});

it("takes only purposes it knows from an address", () => {
  expect(asPurpose("follow_up")).toBe("follow_up");
  expect(asPurpose("<script>")).toBeNull();
  expect(asPurpose(null)).toBeNull();
});

it("guesses someone's mail from their address", () => {
  expect(["mira@gmail.com", "mira@hotmail.com", "mira@outlook.fi", "mira@kuura.example", undefined].map(likelyMail)).toEqual(
    ["gmail", "outlook", "outlook", "program", "program"],
  );
});

describe("opening an email", () => {
  const email = { to: "neea+jobs@kaarnavene.example", subject: "R&D? Yes", body: "Hello Neea,\n\n50% & more", from: "mira@live.com" };
  const read = (href: string) => Object.fromEntries(new URL(href).searchParams);

  it("fills in Gmail", () => {
    const href = composeHref("gmail", email);
    expect(href).toMatch(/^https:\/\/mail\.google\.com\/mail\/\?/);
    expect(read(href)).toEqual({ view: "cm", fs: "1", to: email.to, su: email.subject, body: email.body });
  });

  it("fills in the Outlook that goes with the address", () => {
    const href = composeHref("outlook", email);
    expect(href).toMatch(/^https:\/\/outlook\.live\.com\/mail\/0\/deeplink\/compose\?/);
    expect(read(href)).toEqual({ to: email.to, subject: email.subject, body: email.body });
    expect(composeHref("outlook", { ...email, from: "mira@kuura.example" })).toMatch(/^https:\/\/outlook\.office\.com\/mail\/deeplink/);
  });

  it("gives a mail program its own line ends, and no one's address when there's none", () => {
    expect(composeHref("program", email)).toBe(
      "mailto:neea%2Bjobs@kaarnavene.example?subject=R%26D%3F%20Yes&body=Hello%20Neea%2C%0D%0A%0D%0A50%25%20%26%20more",
    );
    expect(composeHref("program", { ...email, to: null })).toMatch(/^mailto:\?subject=/);
    expect(read(composeHref("gmail", { ...email, to: null }))).not.toHaveProperty("to");
  });
});
