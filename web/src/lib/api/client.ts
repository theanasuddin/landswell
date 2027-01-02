import createClient, { type Middleware } from "openapi-fetch";

import { demoToken } from "@/lib/demo";
import { publicEnv } from "@/lib/env";
import { getSupabase } from "@/lib/supabase/client";

import { fetchAndSay } from "./busy";
import type { components, paths } from "./schema";

export type Schemas = components["schemas"];
export type Me = Schemas["MeOut"];
export type Profile = Schemas["ProfileOut"];
export type ProfileInput = Schemas["ProfileIn"];
export type Preferences = Schemas["PreferencesOut"];
export type PreferencesInput = Schemas["PreferencesIn"];
export type JobSummary = Schemas["JobSummaryOut"];
export type Job = Schemas["JobOut"];
export type JobList = Schemas["JobListOut"];
export type JobFilterOptions = Schemas["JobFiltersOut"];
/** Filters of the Jobs page that someone keeps, and how many jobs are new in them. */
export type SavedSearch = Schemas["SavedSearchOut"];
export type SavedSearches = Schemas["SavedSearchesOut"];
export type SavedSearchInput = Schemas["SavedSearchIn"];
export type Facet = Schemas["FacetOut"];
export type Company = Schemas["CompanyOut"];
/** A job board we don't read yet, and what a look for an employer brought up. */
export type FoundEmployer = Schemas["FoundCompanyOut"];
export type EmployerLook = Schemas["CompanyLookOut"];
/** What's known about an employer, and what someone has added themselves. */
export type KnownEmployer = Schemas["KnownEmployerOut"];
export type EmployerNote = Schemas["EmployerNoteOut"];
export type EmployerSource = Schemas["EmployerSourceOut"];
export type ReadingStep = Schemas["ReadingStepOut"];
/** What we make of a link, a text, a page or a file that someone gives us to add a job from. */
export type Look = Schemas["LookOut"];
export type FoundAd = Schemas["FoundAdOut"];
/** Someone an ad names for questions. */
export type Contact = Schemas["ContactOut"];
/** What someone says about a job that they add. */
export type JobFactsInput = Schemas["JobFactsIn"];
export type JobInput = Schemas["JobIn"];
export type Requirements = Schemas["RequirementsOut"];
export type JobSkill = Schemas["JobSkillOut"];
export type FullProfile = Schemas["FullProfileOut"];
export type ProfileItem = Schemas["ProfileItemOut"];
export type ProfileItemInput = Schemas["ProfileItemIn"];
export type SpokenLanguage = Schemas["SpokenLanguage"];
export type OwnSection = Schemas["OwnSectionOut"];
export type OwnSectionInput = Schemas["OwnSection"];
/** Something with a place and dates in one of them. */
export type OwnEntry = Schemas["OwnEntry"];
export type DocumentSummary = Schemas["DocumentOut"];
export type DocumentDetail = Schemas["DocumentDetailOut"];
export type DocumentList = Schemas["DocumentListOut"];
/** A certificate, a diploma, a reference or a work sample. */
export type Attachment = Schemas["AttachmentOut"];
export type AttachmentKind = Attachment["kind"];
/** With what it can add to the profile, and what of it nobody needs to see. */
export type AttachmentDetail = Schemas["AttachmentDetailOut"];
export type AttachmentList = Schemas["AttachmentListOut"];
/** Something it says that isn't on the profile. */
export type PaperFact = Schemas["PaperFactOut"];
export type AttachmentInput = Schemas["AttachmentIn"];
/** What of it goes on the profile, what doesn't, and what's asked again. */
export type FactsInput = Partial<Schemas["FactsIn"]>;
/** A place on a page, in parts of its width and height. */
export type Spot = Schemas["SpotOut"];
/** A document that someone makes here besides a CV and letters. */
export type Sheet = Schemas["SheetOut"];
export type Sheets = Schemas["SheetsOut"];
export type SheetPage = Schemas["SheetPageOut"];
export type SheetKind = Sheet["kind"];
export type SheetContent = SheetPage["content"];
export type SheetInput = Schemas["SheetIn"];
export type SheetNewInput = Schemas["SheetNewIn"];
export type Referee = Schemas["Referee"];
export type ChosenProject = Schemas["ChosenProject"];
export type TextPart = Schemas["TextPart"];
export type ProjectToPick = Schemas["ProjectToPickOut"];
/** What goes out with an application: what the ad asks for, what we'd send, and what's missing. */
export type Pack = Schemas["PackOut"];
export type PackPart = Schemas["PackPartOut"];
export type PackInput = Schemas["PackIn"];
/** A kind of document that an ad can ask for. */
export type Wanted = Schemas["AskOut"]["what"];
export type Draft = Schemas["Draft"];
export type LineRange = Schemas["LineRange"];
export type ReviewedCv = Schemas["ReviewedCvIn"];
export type Match = Schemas["MatchOut"];
export type Breakdown = Schemas["BreakdownOut"];
export type Explanation = Schemas["ExplanationOut"];
export type RequirementLine = Schemas["RequirementLineOut"];
export type FeedbackInput = Schemas["FeedbackIn"];
export type BestMatches = Schemas["BestMatchesOut"];
/** What the scout picked for someone today. */
export type Picks = Schemas["PicksOut"];
export type Scoring = Schemas["ScoringOut"];
export type ScoringInput = Schemas["ScoringIn"];
/** Something everyone gets so much of per day. */
export type Share = Schemas["ShareOut"];
export type Part = Schemas["PartOut"];
/** What one language model did in the last 24 hours, for everyone together. */
export type ModelUse = Schemas["ModelUseOut"];
/** Which model someone wants for what, and the account that pays for the ones that aren't free. */
export type ModelChoices = Schemas["ModelChoicesOut"];
export type ModelCompany = ModelChoices["companies"][number]["company"];
export type WorkKind = ModelChoices["work"][number]["kind"];
/** One of the free models that everyone here shares. */
export type SharedModel = Schemas["SharedModelOut"];
export type ModelAccount = Schemas["ModelAccountOut"];
export type ModelConnection = Schemas["ModelConnectionOut"];
export type ModelProvider = Schemas["ModelProviderOut"];
/** What there is to pick from with an account of one's own. */
export type Offer = Schemas["OfferOut"];
export type OfferedModel = Schemas["OfferedModelOut"];
/** An app such as Claude that uses Landswell for someone. */
export type Assistant = Schemas["AssistantOut"];
export type AssistantWish = Schemas["AssistantWishIn"];
export type AssistantAnswer = Schemas["AssistantAnswerIn"];
/** Which emails someone gets, and when. */
export type EmailSettings = Schemas["EmailSettingsOut"];
export type EmailSettingsInput = Schemas["EmailSettingsIn"];
/** All that the link in an email can change. */
export type EmailSwitches = Schemas["EmailSwitches"];
export type Ratings = Schemas["RatingsOut"];
export type RatingReport = Schemas["RatingReportOut"];
/** Where someone is with a job, for wherever the job is shown. */
export type ApplicationRef = Schemas["ApplicationRefOut"];
export type Application = Schemas["ApplicationOut"];
export type ApplicationList = Schemas["ApplicationListOut"];
export type ApplicationDetail = Schemas["ApplicationDetailOut"];
export type ApplicationEvent = Schemas["EventOut"];
export type ApplicationInput = Schemas["ApplicationIn"];
export type NextStep = Schemas["NextStep"];
/** A talk with an employer: when, where and with whom. */
export type Interview = Schemas["InterviewOut"];
export type InterviewInput = Schemas["InterviewIn"];
/** What we found in an invitation that someone pasted. */
export type Invitation = Schemas["InvitationOut"];
export type Moment = Schemas["MomentOut"];
/** Likely questions, what helps with each, and what to have at hand on the day. */
export type Preparation = Schemas["PreparationOut"];
export type InterviewQuestion = Schemas["InterviewQuestionOut"];
export type InterviewQuestionInput = Schemas["InterviewQuestionIn"];
export type InterviewQuestionChange = Schemas["InterviewQuestionChange"];
/** Something for an answer: a line of the profile, or what only the person knows. */
export type Help = Schemas["HelpOut"];
/** An answer that someone has practised, and what to make of it. */
export type Try = Schemas["TryOut"];
export type TryInput = Schemas["TryIn"];
export type Remark = Schemas["RemarkOut"];
/** Something on the board that slips, and what it's about. */
export type Nudge = Schemas["NudgeOut"];
/** How far the letter for an application is. */
export type LetterStanding = Schemas["LetterStandingOut"];
/** A letter, an answer to a question in a form, or an email, with what the checks found in it. */
export type WrittenText = Schemas["TextOut"];
export type WrittenTexts = Schemas["TextsOut"];
export type CheckedSentence = Schemas["CheckedSentenceOut"];
/** What the ad wants to read in an application, in its own sentences. */
export type AdWishes = WrittenTexts["wishes"];
export type LetterLength = WrittenText["length"];
export type WritingStep = Schemas["WritingStepOut"];
export type SourceLine = Schemas["SourceLineOut"];
export type LetterInput = Schemas["LetterIn"];
/** In the demo: an answer that a visitor can watch being written. */
export type RecordedAnswer = Schemas["RecordedAnswerOut"];
/** How a letter sounds: one of five tones, or the person's own way. */
export type VoiceName = WrittenTexts["usual_tone"];
/** What a letter begins with. */
export type Opening = NonNullable<WrittenText["opens"]>;
/** How someone writes: their own texts, what we found in them, and what they chose. */
export type WritingPage = Schemas["WritingOut"];
export type WritingChoices = Schemas["WritingChoices"];
export type Tone = Schemas["ToneOut"];
export type WritingSample = Schemas["SampleOut"];
export type Manner = Schemas["MannerOut"];
export type QuestionInput = Schemas["QuestionIn"];
/** What stands on the page around a letter. */
export type LetterFrame = NonNullable<WrittenText["around"]>;
/** What an employer's form asks, and the form behind an application's ad. */
export type EmployerForm = Schemas["FormOut"];
export type FormField = EmployerForm["fields"][number];
export type JobForm = Schemas["JobFormOut"];
/** What stands above an email: what it's for, to whom it goes, and its subject. */
export type EmailHead = Schemas["EmailHeadOut"];
export type EmailHeadInput = Schemas["EmailHeadIn"];
export type EmailPurpose = EmailHead["purpose"];
export type EmailInput = Schemas["EmailIn"];
/** An email that can be written now, and why it's a good moment. */
export type EmailOffer = Schemas["EmailOfferOut"];
/** Who there is to write to about an application, and what for. */
export type Contacts = Schemas["ContactsOut"];
export type Person = Schemas["PersonOut"];
export type PersonInput = Schemas["PersonIn"];
export type SentenceDecision = Schemas["DecisionIn"]["decision"];
/** The CV for one job, with every change in its place. */
export type CvForJob = Schemas["CvOut"];
export type CvDocument = Schemas["CvDocumentOut"];
export type CvEntry = Schemas["CvEntryOut"];
export type CvText = Schemas["CvTextOut"];
export type CvChange = Schemas["CvChangeOut"];
export type CvWording = Schemas["CvWordingIn"];
/** A CV for one kind of work. */
export type CvVersion = Schemas["CvVersionOut"];
export type CvVersions = Schemas["CvVersionsOut"];
export type CvVersionPage = Schemas["CvVersionPageOut"];
export type CvVersionInput = Schemas["CvVersionIn"];
/** What an open application can be about. */
export type WorkChoices = Schemas["WorkChoicesOut"];
export type OpenApplicationInput = Schemas["UnaskedIn"];
export type NewOpenApplication = Schemas["UnaskedNewIn"];
/** How far the CV for an application is. */
export type CvStanding = Schemas["CvStandingOut"];
/** How someone's CV and letters look, and what there is to choose from. */
export type DesignPage = Schemas["DesignOut"];
/** What they chose. Everything they left alone is null, and comes from the style. */
export type DesignChoices = Schemas["Choices"];
export type Design = Schemas["Design"];
export type CvPart = DesignPage["parts"][number];
/** A job, a project or a section of their own, which can be on their CV or not. */
export type Shorter = components["schemas"]["ShorterOut"];
export type CvPiece = DesignPage["pieces"][number];
/** A signature, as shapes of ink. */
export type Ink = Schemas["Ink"];
export type DesignPreview = Schemas["PreviewOut"];
export type DesignPreviewInput = Schemas["PreviewIn"];
/** What software gets out of the PDF, and the same document as plain text. */
export type DesignReading = Schemas["ReadingOut"];
export type Notices = Schemas["NoticesOut"];
export type Notice = Schemas["NoticeOut"];
export type DesignReadingInput = Schemas["ReadingIn"];
/** What the jobs within reach ask for, and how far applications got. */
export type Market = Schemas["MarketOut"];
export type Trends = Schemas["TrendsOut"];
export type Progress = Schemas["ProgressOut"];
/** What the Agent page starts with: earlier chats, goals to begin with, and how many are left. */
export type AgentStart = Schemas["AgentOut"];
export type ChatRef = Schemas["ChatRefOut"];
/** A goal and the questions that followed it. Each of them is a run. */
export type Chat = Schemas["ChatOut"];
export type Run = Schemas["RunOut"];
export type RunStep = Schemas["StepOut"];
export type Proposal = Schemas["ProposalOut"];
export type NotedJob = Schemas["NotedJobOut"];
export type GoalInput = Schemas["GoalIn"];
export type ReplyInput = Schemas["ReplyIn"];
/** What the list of jobs can be asked for. */
export type JobQuery = NonNullable<paths["/jobs"]["get"]["parameters"]["query"]>;

async function accessToken(): Promise<string | undefined> {
  const visitor = demoToken();
  if (visitor) return visitor;
  // getSession refreshes the access token first if it has expired.
  const { data } = await getSupabase().auth.getSession();
  return data.session?.access_token;
}

const withAccessToken: Middleware = {
  async onRequest({ request }) {
    const token = await accessToken();
    if (token) request.headers.set("Authorization", `Bearer ${token}`);
    return request;
  },
};

let client: ReturnType<typeof createClient<paths>> | undefined;

/** Typed client for the Landswell API. Types come from web/openapi.json. */
export function getApi() {
  if (!client) {
    client = createClient<paths>({ baseUrl: publicEnv().apiUrl, fetch: fetchAndSay });
    client.use(withAccessToken);
  }
  return client;
}
