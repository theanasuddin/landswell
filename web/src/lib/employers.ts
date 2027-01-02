import type { Company } from "@/lib/api/client";
import { countOf } from "@/lib/agent";
import { filtersToSearch, NO_FILTERS } from "@/lib/jobs";

const DAY = 24 * 60 * 60 * 1000;

const SYSTEMS: Record<string, string> = {
  greenhouse: "Greenhouse",
  lever: "Lever",
  ashby: "Ashby",
  recruitee: "Recruitee",
  teamtailor: "Teamtailor",
  workable: "Workable",
  smartrecruiters: "SmartRecruiters",
  personio: "Personio",
};

/** The system an employer keeps its job board on, the way it writes itself. */
export function systemName(ats: string): string {
  return SYSTEMS[ats] ?? ats;
}

/** What we take from the sites where many employers advertise, and why not everything. */
export const WHAT_WE_TAKE: Record<string, string> = {
  platsbanken:
    "The job site of Sweden's public employment service. Landswell takes its jobs in IT and data whose ad is in English.",
  himalayas: "Remote jobs. Landswell takes those in software, data and AI that people in Finland may apply to.",
  valtiolle: "The jobs of the Finnish state. Landswell takes those in software, data, AI and IT. Most ads are in Finnish.",
  kuntarekry:
    "The jobs of Finland's cities, towns and wellbeing services counties. Landswell takes those in software, data, AI and IT. Most ads are in Finnish.",
};

const JOB_SITES: Record<string, string> = {
  "arbetsformedlingen.se": "Platsbanken",
  "himalayas.app": "Himalayas",
  "valtiolle.fi": "Valtiolle.fi",
  "kuntarekry.fi": "Kuntarekry",
};

/** The job site that a link leads to, or null for an employer's own pages. */
export function jobSiteOf(link: string | null): string | null {
  if (!link || !URL.canParse(link)) return null;
  return JOB_SITES[new URL(link).hostname.replace(/^www\./, "")] ?? null;
}

/** All its open jobs, also those outside someone's places. */
export function jobsAtHref(company: Pick<Company, "slug">): string {
  return `/jobs${filtersToSearch({ ...NO_FILTERS, company: [company.slug], places: "all" })}`;
}

/** "9 jobs", or since when we couldn't read them. Boards are read several times a day, so after a whole
 * day something is wrong. */
export function boardLabel(company: Pick<Company, "open_jobs" | "last_success_at">, now: number = Date.now()): string {
  if (!company.last_success_at) return "Not read yet";
  const read = new Date(company.last_success_at);
  if (now - read.getTime() > DAY) {
    return `Not read since ${read.toLocaleDateString("en-GB", { day: "numeric", month: "long" })}`;
  }
  return company.open_jobs ? countOf(company.open_jobs, "job") : "No jobs now";
}
