import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { applicationChanged } from "./applications";
import { getApi, type NewOpenApplication, type OpenApplicationInput } from "./client";
import { call } from "./errors";
import { allTextsKey, applicationKey, cvsKey, kindsOfWorkKey, packsKey, preparationsKey } from "./keys";
import { boardChanged } from "./queries";

/** What an open application can be about, with the kinds someone looks for first. */
export function useKindsOfWork() {
  return useQuery({
    queryKey: kindsOfWorkKey,
    queryFn: () => call(getApi().GET("/open-applications/kinds")),
  });
}

/** Write to an employer that hasn't advertised a job. It goes on the board like any other. */
export function useBeginOpenApplication() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: NewOpenApplication) => call(getApi().POST("/open-applications", { body })),
    onSuccess: (application) => {
      queryClient.setQueryData(applicationKey(application.id), application);
      boardChanged(queryClient, application.job.id, application.job.application);
    },
  });
}

/** Another kind of work, title or place. What's asked for changes with it, and the CV too. */
export function useChangeOpenApplication(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: OpenApplicationInput) =>
      call(getApi().PUT("/open-applications/{application_id}", { params: { path: { application_id: id } }, body })),
    onSuccess: (application) => {
      applicationChanged(queryClient, application);
      // What comes first on the CV and in the letter goes by the kind of work.
      for (const queryKey of [applicationKey(id), cvsKey, allTextsKey, packsKey, preparationsKey]) {
        void queryClient.invalidateQueries({ queryKey });
      }
    },
  });
}
