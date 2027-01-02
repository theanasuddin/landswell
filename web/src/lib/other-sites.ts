/** Job sites that Landswell doesn't read, because their terms say no or because they have no feed.
 * Their own search opens instead, with the words filled in. */
export interface OtherSite {
  name: string;
  /** What someone finds there, in a few words. */
  about: string;
  href: (words: string, town: string) => string;
}

const search = (page: string, asked: Record<string, string>) => {
  const filled = Object.entries(asked).filter(([, value]) => value);
  return filled.length ? `${page}?${new URLSearchParams(filled)}` : page;
};

/** "Ääni & kuva" as "aani-kuva", for a site that keeps the words in its address. */
const slug = (words: string) =>
  words
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .replace(/[^a-z0-9]+/gi, "-")
    .replace(/^-|-$/g, "");

export const OTHER_SITES: readonly OtherSite[] = [
  {
    name: "LinkedIn",
    about: "All kinds of jobs, everywhere",
    href: (words, town) =>
      search("https://www.linkedin.com/jobs/search/", { keywords: words, location: town || "Finland" }),
  },
  {
    name: "Duunitori",
    about: "All kinds of jobs in Finland",
    href: (words, town) => search("https://duunitori.fi/tyopaikat", { haku: words, alue: town.toLowerCase() }),
  },
  {
    name: "Job Market Finland",
    about: "The public employment services",
    href: (words) => search("https://tyomarkkinatori.fi/en/personal-customers/vacancies", { q: words }),
  },
  {
    name: "Work in Finland",
    about: "For people from abroad",
    href: (words) => search("https://www.workinfinland.com/en/open-jobs/", { query: words }),
  },
  {
    name: "JobTeaser",
    about: "For students and graduates",
    href: (words) => search("https://www.jobteaser.com/en/job-offers", { q: words }),
  },
  {
    name: "Jobly",
    about: "All kinds of jobs in Finland",
    href: (words) => search("https://www.jobly.fi/en/jobs", { search: words }),
  },
  {
    name: "Indeed",
    about: "Ads from many other sites",
    href: (words, town) => search("https://fi.indeed.com/jobs", { q: words, l: town }),
  },
  {
    name: "The Hub",
    about: "Startups in Finland",
    href: (words) => search("https://thehub.io/jobs", { countryCode: "FI", search: words }),
  },
  {
    name: "Careerjet",
    about: "Ads from many other sites",
    href: (words, town) =>
      slug(words)
        ? `https://www.careerjet.fi/tyopaikat-${slug(words).toLowerCase()}${slug(town) ? `/${slug(town)}` : ""}`
        : "https://www.careerjet.fi/",
  },
  {
    name: "Jobs in Helsinki",
    about: "Jobs in English around Helsinki",
    href: (words) =>
      words
        ? `https://jobsinhelsinki.com/jobs/${encodeURIComponent(words).replaceAll("%20", "+")}`
        : "https://jobsinhelsinki.com/",
  },
  {
    name: "JobCrawls",
    about: "Opens its list for software",
    href: () => "https://www.jobcrawls.com/en/jobs?field=software+engineering",
  },
  {
    name: "Academic Positions",
    about: "Opens its list for computer science",
    href: () => "https://academicpositions.com/jobs/field/computer-science-mf/country/finland",
  },
];

/** Places that are no town, so a site would look for a town of that name. */
const NO_TOWN = /^(?:finland|suomi|europe|eu|nordics|remote|anywhere|worldwide|home)$/i;

/** The first town among the places someone wants to work in: "Tampere, Finland" is "Tampere". */
export function firstTown(places: readonly string[]): string {
  return places.map((place) => place.split(",")[0].trim()).find((town) => town && !NO_TOWN.test(town)) ?? "";
}
