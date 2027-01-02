import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { demoToken } from "@/lib/demo";

import type { PlaceValues } from "@/lib/models";

import { getApi, type ModelChoices, type ModelCompany, type ModelConnection, type WorkKind } from "./client";
import { call } from "./errors";
import { allTextsKey, connectedModelsKey, creditKey, modelChoicesKey, modelPlacesKey, offeredModelsKey } from "./keys";

/** Which model someone wants for what, and their account at OpenRouter. The demo asks no models. We look
 * at that just before we'd ask, because a page that has only come to life doesn't know where it is. */
export function useModelChoices() {
  return useQuery({
    queryKey: modelChoicesKey,
    queryFn: () => call(getApi().GET("/models/choices")),
    enabled: () => typeof document === "undefined" || demoToken() === null,
  });
}

/** Everything they could pick with an account. The prices are of today, not of this minute. */
export function useOfferedModels(enabled: boolean) {
  return useQuery({
    queryKey: offeredModelsKey,
    queryFn: () => call(getApi().GET("/models/offered")),
    staleTime: 30 * 60_000,
    enabled,
  });
}

/** The companies that people can bring a key from. */
export function usePlaces() {
  return useQuery({
    queryKey: modelPlacesKey,
    queryFn: () => call(getApi().GET("/models/places")),
    staleTime: Infinity,
  });
}

/** What an account of theirs has, or a program on their computer. */
export function useConnectedModels({ id, connected_at }: ModelConnection, enabled = true) {
  return useQuery({
    // With another key it may have others.
    queryKey: connectedModelsKey(id, connected_at),
    queryFn: () =>
      call(getApi().GET("/models/connections/{connection_id}/models", { params: { path: { connection_id: id } } })),
    staleTime: 10 * 60_000,
    retry: false,
    enabled,
  });
}

/** What OpenRouter says about our key to their account. */
export function useCredit(enabled: boolean) {
  return useQuery({
    queryKey: creditKey,
    queryFn: () => call(getApi().GET("/models/account")),
    enabled,
  });
}

function useChange<Wanted>(change: (wanted: Wanted) => Promise<ModelChoices>) {
  const queryClient = useQueryClient();
  return useMutation({
    scope: { id: "models" },
    mutationFn: change,
    onSuccess: (choices) => {
      queryClient.setQueryData<ModelChoices>(modelChoicesKey, choices);
      // A better model may be there now for a letter that has been written already.
      void queryClient.invalidateQueries({ queryKey: allTextsKey });
    },
  });
}

/** A model for one or more kinds of work. Without a name it's left to us again. */
export type Pick = { kinds: WorkKind[]; name: string | null; own?: boolean; at?: string | null };

export function usePickModel() {
  return useChange(async ({ kinds, name, own = false, at = null }: Pick) => {
    let choices: ModelChoices | undefined;
    // The agent asks the most of a model. One that can do its work isn't tried again for the others.
    for (const kind of [...kinds].sort((one, other) => Number(other === "agent") - Number(one === "agent"))) {
      choices = await call(
        getApi().PUT("/models/choices/{kind}", { params: { path: { kind } }, body: { name, own, at } }),
      );
    }
    return choices!;
  });
}

/** Whether a company's models may read anything of theirs. */
export function useLetCompanyRead() {
  return useChange(({ company, allowed }: { company: ModelCompany; allowed: boolean }) =>
    call(getApi().PUT("/models/companies/{company}", { params: { path: { company } }, body: { allowed } })),
  );
}

/** With what OpenRouter sent back with them. */
export function useConnectAccount() {
  return useChange((body: { code: string; verifier: string }) => call(getApi().POST("/models/account", { body })));
}

/** An account for models at any company, or a server of their own. */
export function useConnectPlace() {
  return useChange(({ provider, key, place, name, speaks, header }: { provider: string } & PlaceValues) =>
    call(
      getApi().POST("/models/connections", {
        body: {
          provider,
          key: key || null,
          place: place || null,
          ...(provider === "custom" ? { name: name || null, speaks, header: header || null } : {}),
        },
      }),
    ),
  );
}

export function useChangeKey() {
  return useChange(({ id, key }: { id: string; key: string }) =>
    call(
      getApi().PUT("/models/connections/{connection_id}", { params: { path: { connection_id: id } }, body: { key } }),
    ),
  );
}

export function useDisconnectPlace() {
  return useChange((id: string) =>
    call(getApi().DELETE("/models/connections/{connection_id}", { params: { path: { connection_id: id } } })),
  );
}

export function useDisconnectAccount() {
  return useChange(() => call(getApi().DELETE("/models/account")));
}
