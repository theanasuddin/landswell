import { hashKey, useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { getApi, type CvChange, type CvForJob, type CvVersionPage, type CvWording } from "./client";
import { call } from "./errors";
import { download, type FileFormat } from "./files";
import { follow, isFollowed } from "./follow";
import {
  applicationKey,
  applicationsKey,
  cvKey,
  cvLengthKey,
  cvsKey,
  cvVersionKey,
  cvVersionsKey,
  designPreviewsKey,
} from "./keys";

/** Which CV someone changes: the one for a job, or a version that they keep for several. */
export type CvOf = { application: string } | { version: string };

const pathOf = (applicationId: string) => ({ path: { application_id: applicationId } });
/** One CV is written at a time for each application. */
const workOn = (applicationId: string) => `cv-${applicationId}`;

/** The CV for one job, with the changes that wait for a yes or no. */
export function useCv(applicationId: string) {
  return useQuery({
    queryKey: cvKey(applicationId),
    queryFn: () => call(getApi().GET("/applications/{application_id}/cv", { params: pathOf(applicationId) })),
    refetchInterval: ({ state }) =>
      state.data?.status === "writing" && !isFollowed(workOn(applicationId)) ? 2_000 : false,
  });
}

/** How many pages the finished CV takes. It has to be set in type for that, so it comes a little later. */
export function useCvLength(applicationId: string, finished: boolean) {
  return useQuery({
    queryKey: cvLengthKey(applicationId),
    queryFn: () => call(getApi().GET("/applications/{application_id}/cv/length", { params: pathOf(applicationId) })),
    enabled: finished,
  });
}

/** It looks different on paper now. A CV that's ready shows in the application's history and on
 * the board too. */
function cvChanged(queryClient: QueryClient, applicationId: string) {
  void queryClient.invalidateQueries({ queryKey: cvLengthKey(applicationId) });
  void queryClient.invalidateQueries({ queryKey: designPreviewsKey });
  void queryClient.invalidateQueries({ queryKey: applicationKey(applicationId) });
  void queryClient.invalidateQueries({ queryKey: applicationsKey });
  // The list of them says how many CVs begin from each.
  void queryClient.invalidateQueries({ queryKey: cvVersionsKey });
}

/** A version is different now, and with it every CV that begins from it. */
export function versionChanged(queryClient: QueryClient, page: CvVersionPage) {
  const key = cvVersionKey(page.id);
  queryClient.setQueryData(key, page);
  void queryClient.invalidateQueries({
    queryKey: cvsKey,
    predicate: ({ queryKey }) => hashKey(queryKey) !== hashKey(key),
  });
}

/** Look for what to change. Done as soon as the work has begun, and the steps come in after. */
export function useSuggestCv(applicationId: string) {
  const queryClient = useQueryClient();
  const again = () => void queryClient.invalidateQueries({ queryKey: cvKey(applicationId) });
  return useMutation({
    mutationFn: () =>
      follow<CvForJob>(
        call<ReadableStream | null>(
          getApi().POST("/applications/{application_id}/cv", { params: pathOf(applicationId), parseAs: "stream" }),
        ),
        {
          idOf: () => workOn(applicationId),
          onState: (cv) => queryClient.setQueryData(cvKey(applicationId), cv),
          // A stream that broke off isn't the end of the work.
          onEnd: () => {
            again();
            cvChanged(queryClient, applicationId);
          },
        },
      ),
    onError: again,
  });
}

/** Something the person says about the CV. One after the other, so the last answer is the
 * newest state. */
function useChangingCvForJob<Said>(applicationId: string, say: (said: Said) => Promise<CvForJob>) {
  const queryClient = useQueryClient();
  return useMutation({
    scope: { id: workOn(applicationId) },
    mutationFn: say,
    onSuccess: (cv) => {
      queryClient.setQueryData(cvKey(applicationId), cv);
      cvChanged(queryClient, applicationId);
    },
    // Another tab may have changed it, or the profile.
    onError: () => void queryClient.invalidateQueries({ queryKey: cvKey(applicationId) }),
  });
}

/** The same for either kind of CV. */
function useChangingCv<Said>(
  of: CvOf,
  forJob: (applicationId: string, said: Said) => Promise<CvForJob>,
  forVersion: (versionId: string, said: Said) => Promise<CvVersionPage>,
) {
  const queryClient = useQueryClient();
  const isVersion = "version" in of;
  const key = isVersion ? cvVersionKey(of.version) : cvKey(of.application);
  return useMutation({
    scope: { id: isVersion ? `cv-version-${of.version}` : workOn(of.application) },
    mutationFn: async (said: Said) => {
      if (isVersion) versionChanged(queryClient, await forVersion(of.version, said));
      else {
        queryClient.setQueryData(key, await forJob(of.application, said));
        cvChanged(queryClient, of.application);
      }
    },
    // Another tab may have changed it, or the profile.
    onError: () => void queryClient.invalidateQueries({ queryKey: key }),
  });
}

export function useDecideOnChange(of: CvOf) {
  return useChangingCv(
    of,
    (application_id, { id, state }: Pick<CvChange, "id" | "state">) =>
      call(
        getApi().PUT("/applications/{application_id}/cv/changes/{change_id}", {
          params: { path: { application_id, change_id: id } },
          body: { state },
        }),
      ),
    (version_id, { id, state }) =>
      call(
        getApi().PUT("/cv-versions/{version_id}/changes/{change_id}", {
          params: { path: { version_id, change_id: id } },
          body: { state },
        }),
      ),
  );
}

export function useAcceptAllChanges(applicationId: string) {
  return useChangingCvForJob(applicationId, () =>
    call(getApi().POST("/applications/{application_id}/cv/accept", { params: pathOf(applicationId) })),
  );
}

/** A headline, a summary or a line in their own words. */
export function useWriteByHand(of: CvOf) {
  return useChangingCv(
    of,
    (applicationId, body: CvWording) =>
      call(getApi().PUT("/applications/{application_id}/cv/wording", { params: pathOf(applicationId), body })),
    (version_id, body) => call(getApi().PUT("/cv-versions/{version_id}/wording", { params: { path: { version_id } }, body })),
  );
}

/** Which skills it names, in their order. */
export function useListSkills(of: CvOf) {
  return useChangingCv(
    of,
    (applicationId, names: string[]) =>
      call(getApi().PUT("/applications/{application_id}/cv/skills", { params: pathOf(applicationId), body: { names } })),
    (version_id, names) =>
      call(getApi().PUT("/cv-versions/{version_id}/skills", { params: { path: { version_id } }, body: { names } })),
  );
}

/** Do without a job, a project or a degree on this CV, or put it back. */
export function useLeaveOut(of: CvOf) {
  return useChangingCv(
    of,
    (application_id, { key, leftOut }: { key: string; leftOut: boolean }) =>
      call(
        getApi().PUT("/applications/{application_id}/cv/entries/{key}", {
          params: { path: { application_id, key } },
          body: { left_out: leftOut },
        }),
      ),
    (version_id, { key, leftOut }) =>
      call(
        getApi().PUT("/cv-versions/{version_id}/entries/{key}", {
          params: { path: { version_id, key } },
          body: { left_out: leftOut },
        }),
      ),
  );
}

export function useStartCvOver(applicationId: string) {
  return useChangingCvForJob(applicationId, () =>
    call(getApi().DELETE("/applications/{application_id}/cv", { params: pathOf(applicationId) })),
  );
}

/** Begin from a version, or from their profile when it's null. */
export function useBeginFrom(applicationId: string) {
  return useChangingCvForJob(applicationId, (version: string | null) =>
    call(getApi().PUT("/applications/{application_id}/cv/start", { params: pathOf(applicationId), body: { version } })),
  );
}

/** Saves a CV as a file: the one for a job, or their profile when there's no job. */
export function useDownloadCv(applicationId: string | null) {
  return useMutation({
    mutationFn: (format: FileFormat) =>
      download(
        applicationId === null
          ? getApi().GET("/profile/cv/{format}", { params: { path: { format } }, parseAs: "blob" })
          : getApi().GET("/applications/{application_id}/cv/{format}", {
              params: { path: { application_id: applicationId, format } },
              parseAs: "blob",
            }),
      ),
  });
}
