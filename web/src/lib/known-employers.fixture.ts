import type { EmployerNote, EmployerSource, KnownEmployer } from "@/lib/api/client";

export const SITE: EmployerSource = {
  id: "s1", kind: "site", title: "About us", place: "kaarnavene.fi", url: "https://kaarnavene.fi/about",
  published_on: null, read_at: "2026-12-30T10:00:00Z", mine: false,
};
export const REGISTER: EmployerSource = {
  ...SITE, id: "s2", kind: "register", title: "Kaarnavene Oy", place: "Business register", url: "https://register.example/1",
};
export const TALK: EmployerSource = { ...SITE, id: "s3", kind: "file", title: "talk.pdf", place: null, url: null, mine: true };

export function noteOf(id: string, changes: Partial<EmployerNote> = {}): EmployerNote {
  return { id, about: "does", says: `Note ${id}.`, quote: `words ${id}`, source_id: "s1", struck: false, ...changes };
}

/** An employer that somebody has read up on. */
export const KNOWN: KnownEmployer = {
  key: "kaarnavene",
  name: "Kaarnavene",
  website: "https://www.kaarnavene.fi/",
  made_up: false,
  registered: {
    number: "1234567-8", name: "Kaarnavene Oy", url: "https://register.example/1", since: "2016-03-01",
    town: "Tampere", does: "Computer programming activities", trouble: null,
  },
  notes: [
    noteOf("a"),
    noteOf("b"),
    noteOf("c", { about: "news", source_id: "s3" }),
    noteOf("r", { about: "numbers", source_id: "s2" }),
  ],
  sources: [SITE, REGISTER, TALK],
  own_words: "",
  read_at: "2026-12-30T10:00:00Z",
  being_read: false,
  problem: null,
  steps: [{ kind: "look", title: "Found them in the business register", status: "done", found: "kaarnavene.fi", made_by: null }],
  readings_left: 7,
};
