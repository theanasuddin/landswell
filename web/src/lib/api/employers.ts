import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { getApi, type KnownEmployer } from "./client";
import { call } from "./errors";
import { follow, isFollowed } from "./follow";
import { allTextsKey, employerJobsKey, employerKey, preparationsKey, sharesKey } from "./keys";

const pathOf = (key: string) => ({ path: { key } });
const readingOf = (key: string) => `employer-${key}`;

/** What's known about an employer, and what this person has added. */
export function useEmployer(key: string) {
  return useQuery({
    queryKey: employerKey(key),
    queryFn: () => call(getApi().GET("/employers/{key}", { params: pathOf(key) })),
    // Somebody else may have pressed the button, or it's done behind the scenes.
    refetchInterval: ({ state }) => (state.data?.being_read && !isFollowed(readingOf(key)) ? 3_000 : false),
  });
}

/** Their open jobs, and those that the person has saved. */
export function useEmployerJobs(key: string) {
  return useQuery({
    queryKey: employerJobsKey(key),
    queryFn: () => call(getApi().GET("/employers/{key}/jobs", { params: pathOf(key) })),
  });
}

/** Letters are held to the notes, and the questions for an interview build on them. */
function notesChanged(queryClient: QueryClient) {
  void queryClient.invalidateQueries({ queryKey: allTextsKey });
  void queryClient.invalidateQueries({ queryKey: preparationsKey });
  void queryClient.invalidateQueries({ queryKey: sharesKey });
}

/** Have an agent read up on them. Done as soon as it has begun, and the steps come in after. */
export function useReadUp(key: string) {
  const queryClient = useQueryClient();
  const again = () => void queryClient.invalidateQueries({ queryKey: employerKey(key) });
  return useMutation({
    mutationFn: () =>
      follow<KnownEmployer>(
        call<ReadableStream | null>(
          getApi().POST("/employers/{key}/read-up", { params: pathOf(key), parseAs: "stream" }),
        ),
        {
          idOf: () => readingOf(key),
          onState: (known) => queryClient.setQueryData(employerKey(key), known),
          // A stream that broke off isn't the end of the work.
          onEnd: () => {
            again();
            notesChanged(queryClient);
          },
        },
      ),
    onError: again,
  });
}

/** Whatever changes here comes back with everything about them. */
function useChange<Wanted>(key: string, change: (wanted: Wanted) => Promise<KnownEmployer>) {
  const queryClient = useQueryClient();
  return useMutation({
    // One after the other, so that the last answer is the newest state.
    scope: { id: readingOf(key) },
    mutationFn: change,
    onSuccess: (known) => {
      queryClient.setQueryData<KnownEmployer>(employerKey(key), known);
      notesChanged(queryClient);
    },
  });
}

/** What they know themselves. An empty text takes it away. */
export function useSaveOwnWords(key: string) {
  return useChange(key, (text: string) =>
    call(getApi().PUT("/employers/{key}/own", { params: pathOf(key), body: { text } })),
  );
}

/** A page or a file about the employer, for this person alone. */
export function useAddSource(key: string) {
  return useChange(key, (source: string | File) => {
    if (typeof source === "string") {
      return call(getApi().POST("/employers/{key}/links", { params: pathOf(key), body: { url: source } }));
    }
    return call(
      getApi().POST("/employers/{key}/files", {
        params: pathOf(key),
        // The generated type calls a file a string.
        body: { file: source as unknown as string },
        bodySerializer: () => {
          const form = new FormData();
          form.append("file", source);
          return form;
        },
      }),
    );
  });
}

export function useRemoveSource(key: string) {
  return useChange(key, (id: string) =>
    call(getApi().DELETE("/employers/{key}/sources/{source_id}", { params: { path: { key, source_id: id } } })),
  );
}

/** Cross out a note that's wrong or of no use, or bring it back. */
export function useStrikeNote(key: string) {
  return useChange(key, ({ id, struck }: { id: string; struck: boolean }) =>
    call(
      getApi().PUT("/employers/{key}/notes/{note_id}", {
        params: { path: { key, note_id: id } },
        body: { struck },
      }),
    ),
  );
}
