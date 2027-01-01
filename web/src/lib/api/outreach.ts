import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { getApi, type EmailHeadInput, type EmailInput, type Person, type PersonInput, type WrittenText } from "./client";
import { call } from "./errors";
import { applicationPagesKey, contactsKey, employersKey, peopleKey, textsKey } from "./keys";
import { historyChanged, textChanged } from "./texts";

/** Who there is to write to about an application, and which emails make sense now. */
export function useContacts(applicationId: string) {
  return useQuery({
    queryKey: contactsKey(applicationId),
    queryFn: () =>
      call(
        getApi().GET("/applications/{application_id}/contacts", {
          params: { path: { application_id: applicationId } },
        }),
      ),
  });
}

function useEmailChange<Wanted>(
  applicationId: string,
  change: (wanted: Wanted) => Promise<WrittenText>,
  /** What else shows it. */
  also?: readonly string[],
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: change,
    onSuccess: (text) => {
      textChanged(queryClient, applicationId, text);
      historyChanged(queryClient, applicationId);
      if (also) void queryClient.invalidateQueries({ queryKey: also });
    },
    // Another tab may have changed it.
    onError: () => void queryClient.invalidateQueries({ queryKey: textsKey(applicationId) }),
  });
}

/** An email in plain words, which is there at once. */
export function useBeginEmail(applicationId: string) {
  return useEmailChange(applicationId, (body: EmailInput) =>
    call(
      getApi().POST("/applications/{application_id}/emails", {
        params: { path: { application_id: applicationId } },
        body,
      }),
    ),
  );
}

/** Who it goes to, and its subject. */
export function useAddressEmail(applicationId: string, id: string) {
  return useEmailChange(applicationId, (body: EmailHeadInput) =>
    call(getApi().PUT("/texts/{text_id}/email", { params: { path: { text_id: id } }, body })),
  );
}

/** They've sent it, or they haven't after all. The application moves along with that. */
export function useSentEmail(applicationId: string, id: string) {
  const params = { path: { text_id: id } };
  return useEmailChange(
    applicationId,
    (isSent: boolean) =>
      isSent
        ? call(getApi().POST("/texts/{text_id}/sent", { params }))
        : call(getApi().DELETE("/texts/{text_id}/sent", { params })),
    // Whoever it went to is on the employer's page from then on.
    employersKey,
  );
}

// The people at an employer

const pathOf = (key: string) => ({ path: { key } });

export function usePeople(key: string) {
  return useQuery({
    queryKey: peopleKey(key),
    queryFn: () => call(getApi().GET("/employers/{key}/people", { params: pathOf(key) })),
  });
}

function peopleChanged(queryClient: QueryClient, key: string, people: Person[]) {
  queryClient.setQueryData(peopleKey(key), people);
  // They're among those to write to about each application there.
  void queryClient.invalidateQueries({ queryKey: applicationPagesKey });
}

/** Write someone down, or change what's there. */
export function useSavePerson(key: string) {
  const queryClient = useQueryClient();
  return useMutation({
    scope: { id: `people-${key}` },
    mutationFn: ({ id, ...body }: PersonInput & { id?: string }) =>
      id
        ? call(getApi().PUT("/employers/{key}/people/{person_id}", { params: { path: { key, person_id: id } }, body }))
        : call(getApi().POST("/employers/{key}/people", { params: pathOf(key), body })),
    onSuccess: (people) => peopleChanged(queryClient, key, people),
  });
}

export function useForgetPerson(key: string) {
  const queryClient = useQueryClient();
  return useMutation({
    scope: { id: `people-${key}` },
    mutationFn: (id: string) =>
      call(getApi().DELETE("/employers/{key}/people/{person_id}", { params: { path: { key, person_id: id } } })),
    onSuccess: (people) => peopleChanged(queryClient, key, people),
  });
}
