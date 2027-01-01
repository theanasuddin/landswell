import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { getApi, type CvVersionInput } from "./client";
import { versionChanged } from "./cvs";
import { call } from "./errors";
import { download, type FileFormat } from "./files";
import { cvsKey, cvVersionKey, cvVersionLengthKey, cvVersionsKey } from "./keys";

const pathOf = (version_id: string) => ({ path: { version_id } });

/** The versions of their CV that someone keeps, and the kinds of work one can be for. */
export function useCvVersions() {
  return useQuery({ queryKey: cvVersionsKey, queryFn: () => call(getApi().GET("/cv-versions")) });
}

export function useCvVersion(id: string) {
  return useQuery({
    queryKey: cvVersionKey(id),
    queryFn: () => call(getApi().GET("/cv-versions/{version_id}", { params: pathOf(id) })),
  });
}

/** How many pages it takes. */
export function useCvVersionLength(id: string) {
  return useQuery({
    queryKey: cvVersionLengthKey(id),
    queryFn: () => call(getApi().GET("/cv-versions/{version_id}/length", { params: pathOf(id) })),
  });
}

/** A new one: like the CV for a job, or their profile with what these jobs ask for on top. */
export function useAddCvVersion() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: CvVersionInput & { application: string | null }) =>
      call(getApi().POST("/cv-versions", { body })),
    onSuccess: (page) => versionChanged(queryClient, page),
  });
}

/** Another name, or other jobs that it's for. */
export function useRenameCvVersion(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: CvVersionInput) => call(getApi().PUT("/cv-versions/{version_id}", { params: pathOf(id), body })),
    onSuccess: (page) => versionChanged(queryClient, page),
  });
}

/** Make a version say what the CV for a job says. */
export function useMakeVersionLike(applicationId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (version_id: string) =>
      call(
        getApi().PUT("/cv-versions/{version_id}/like/{application_id}", {
          params: { path: { version_id, application_id: applicationId } },
        }),
      ),
    onSuccess: (page) => versionChanged(queryClient, page),
  });
}

/** Put first what the open jobs of its kinds ask for. */
export function useSortCvVersion(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => call(getApi().POST("/cv-versions/{version_id}/sort", { params: pathOf(id) })),
    onSuccess: (page) => versionChanged(queryClient, page),
  });
}

export function useDeleteCvVersion() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      await call(getApi().DELETE("/cv-versions/{version_id}", { params: pathOf(id) }));
      // Its page may still be open, and would ask for it again.
      queryClient.removeQueries({ queryKey: cvVersionKey(id) });
    },
    onSettled: () => void queryClient.invalidateQueries({ queryKey: cvsKey }),
  });
}

export function useDownloadCvVersion(id: string) {
  return useMutation({
    mutationFn: (format: FileFormat) =>
      download(
        getApi().GET("/cv-versions/{version_id}/{format}", {
          params: { path: { version_id: id, format } },
          parseAs: "blob",
        }),
      ),
  });
}
