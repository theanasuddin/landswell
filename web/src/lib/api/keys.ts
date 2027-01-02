/** Where everything the API said is kept, for the queries and for whatever changes them. */

export const meKey = ["me"] as const;
export const sharesKey = ["shares"] as const;
export const modelsKey = ["models"] as const;
/** Which model someone wants for what. */
export const modelChoicesKey = ["model-choices"] as const;
export const creditKey = [...modelChoicesKey, "credit"] as const;
export const offeredModelsKey = ["offered-models"] as const;
export const modelPlacesKey = ["model-places"] as const;
export const connectedModelsKey = (id: string, since: string) => ["connected-models", id, since] as const;
export const emailSettingsKey = ["email-settings"] as const;
export const emailSwitchesKey = (token: string) => ["email-switches", token] as const;
export const profileKey = ["profile"] as const;
export const replacementsKey = ["profile-replacements"] as const;
export const documentsKey = ["documents"] as const;
export const documentKey = (id: string) => ["document", id] as const;
/** Certificates, diplomas, references and work samples. */
export const attachmentsKey = ["attachments"] as const;
export const attachmentKey = (id: string) => [...attachmentsKey, id] as const;
/** Its pages as pictures. They stay the same whatever else changes. */
export const attachmentPageKey = (id: string, page: number) => ["attachment-page", id, page] as const;
/** Documents that someone makes here. They have things from the profile on them. */
export const sheetsKey = ["sheets"] as const;
export const sheetKey = (id: string) => [...sheetsKey, "one", id] as const;
/** What one of them looks like, in the design of their CV. */
export const sheetPagesKey = (id: string) => [...sheetsKey, "pages", id] as const;
/** What goes out with each application. */
export const packsKey = ["packs"] as const;
export const packKey = (applicationId: string) => [...packsKey, applicationId] as const;
/** Everything that lists jobs: the Jobs page, its filters and the best matches on Today. */
export const jobsKey = ["jobs"] as const;
export const jobListKey = [...jobsKey, "list"] as const;
export const jobFiltersKey = [...jobsKey, "filters"] as const;
/** Under the jobs, because the numbers of new ones go down when someone turns a job down. */
export const searchesKey = [...jobsKey, "searches"] as const;
/** The employers whose boards we read, with how many jobs they have open. */
export const companiesKey = [...jobsKey, "companies"] as const;
export const jobSitesKey = [...jobsKey, "sites"] as const;
export const bestMatchesKey = [...jobsKey, "best"] as const;
export const picksKey = [...jobsKey, "picks"] as const;
export const nextRoundKey = [...jobsKey, "next-round"] as const;
/** The pages of single jobs. */
export const jobPagesKey = ["job"] as const;
export const jobKey = (id: number) => [...jobPagesKey, id] as const;
/** The board, and the pages of single applications. */
export const applicationsKey = ["applications"] as const;
/** Under the board's, because whatever changes there can settle one. */
export const nudgesKey = [...applicationsKey, "nudges"] as const;
export const applicationPagesKey = ["application"] as const;
/** What an open application can be about, those the person looks for first. */
export const kindsOfWorkKey = [...jobsKey, "kinds-of-work"] as const;
export const applicationKey = (id: string) => [...applicationPagesKey, id] as const;
/** What's known about single employers. */
export const employersKey = ["employer"] as const;
export const employerKey = (key: string) => [...employersKey, key] as const;
/** Under the jobs, because saving one there or turning it down changes it. */
export const employerJobsKey = (key: string) => [...jobsKey, "employer", key] as const;
/** The letter and the answers of an application. */
export const allTextsKey = ["texts"] as const;
export const textsKey = (applicationId: string) => [...allTextsKey, applicationId] as const;
/** The employer's form, with which of its questions are among the answers already. */
export const jobFormKey = (applicationId: string) => [...applicationKey(applicationId), "form"] as const;
/** Having all of its questions answered. */
export const answerAllKey = (applicationId: string) => ["answer-all", applicationId] as const;
/** Whom to write to about an application, and what for. Under it, because whatever moves the
 * application changes what makes sense. */
export const contactsKey = (applicationId: string) => [...applicationKey(applicationId), "contacts"] as const;
/** The people at an employer that someone has written down. */
export const peopleKey = (key: string) => [...employerKey(key), "people"] as const;
/** What someone has for the interviews of an application. */
export const preparationsKey = ["preparation"] as const;
export const preparationKey = (applicationId: string) => [...preparationsKey, applicationId] as const;
/** A letter before its last draft, to look at next to that one. */
export const previousTextKey = (id: string) => [...allTextsKey, "previous", id] as const;
/** The apps that someone uses Landswell from. */
export const assistantsKey = ["assistants"] as const;
export const assistantWishKey = (wish: object | null) => ["assistant-wish", wish] as const;
/** How someone writes. */
export const writingKey = ["writing"] as const;
export const cvsKey = ["cv"] as const;
export const cvKey = (applicationId: string) => [...cvsKey, applicationId] as const;
/** How many pages each of them takes. That changes with the design, too. */
export const cvLengthsKey = [...cvsKey, "length"] as const;
export const cvLengthKey = (applicationId: string) => [...cvLengthsKey, applicationId] as const;
/** The versions someone keeps. They change with the profile as well. */
export const cvVersionsKey = [...cvsKey, "versions"] as const;
export const cvVersionKey = (id: string) => [...cvsKey, "version", id] as const;
export const cvVersionLengthKey = (id: string) => [...cvLengthsKey, "version", id] as const;
/** What people notice in the one for any job. */
export const noticesKey = [...cvsKey, "noticed"] as const;
export const designKey = ["design"] as const;
/** Under the CVs, because a change on the profile changes them too. */
export const designPreviewsKey = [...cvsKey, "preview"] as const;
export const designReadingsKey = [...designPreviewsKey, "reading"] as const;
/** What could go so that it fits its pages. */
export const shorterKey = [...designPreviewsKey, "shorter"] as const;
export const insightsKey = ["insights"] as const;
export const ratingsKey = ["ratings"] as const;
export const ratingReportKey = ["rating-report"] as const;
/** What the Agent page starts with. */
export const agentKey = ["agent"] as const;
export const chatsKey = ["agent-chat"] as const;
export const chatKey = (id: string) => [...chatsKey, id] as const;
