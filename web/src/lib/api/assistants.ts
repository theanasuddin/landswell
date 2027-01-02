import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { type AssistantAnswer, type AssistantWish, getApi } from "./client";
import { call } from "./errors";
import { assistantsKey, assistantWishKey } from "./keys";

/** The apps that may use Landswell for them. They say yes to one in another tab, so we look again
 * when they come back to this one. */
export function useAssistants() {
  return useQuery({
    queryKey: assistantsKey,
    queryFn: () => call(getApi().GET("/assistants")),
    refetchOnWindowFocus: "always",
  });
}

export function useSendAssistantAway() {
  const queries = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      call(getApi().DELETE("/assistants/{assistant_id}", { params: { path: { assistant_id: id } } })),
    onSettled: () => queries.invalidateQueries({ queryKey: assistantsKey }),
  });
}

/** Who it is that wants in. */
export function useWhoAsks(wish: AssistantWish | null) {
  return useQuery({
    queryKey: assistantWishKey(wish),
    queryFn: () => call(getApi().POST("/assistants/asked", { body: wish! })),
    enabled: wish !== null,
    staleTime: Infinity,
  });
}

/** Says yes or no, and hears where to go then. */
export function useAnswerAssistant() {
  return useMutation({
    mutationFn: (answer: AssistantAnswer) => call(getApi().POST("/assistants/answered", { body: answer })),
  });
}
