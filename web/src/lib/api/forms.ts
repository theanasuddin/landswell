import { useMutation, useMutationState, useQuery, useQueryClient } from "@tanstack/react-query";

import { canBeWritten } from "@/lib/forms";

import { getApi, type JobForm, type QuestionInput, type WrittenText, type WrittenTexts } from "./client";
import { call } from "./errors";
import { follow } from "./follow";
import { answerAllKey, jobFormKey, packKey, textsKey } from "./keys";
import { historyChanged, textChanged } from "./texts";

const JUST_NOW = 60_000;

/** The form behind an application's ad, when its job board lets programs read it. */
export function useJobForm(applicationId: string, enabled: boolean) {
  const queryClient = useQueryClient();
  return useQuery({
    queryKey: jobFormKey(applicationId),
    enabled,
    staleTime: 10 * JUST_NOW,
    queryFn: async () => {
      const found = await call(
        getApi().GET("/applications/{application_id}/form", { params: { path: { application_id: applicationId } } }),
      );
      // What to send goes by what the form has a place for.
      if (found.form && found.read_at && Date.now() - Date.parse(found.read_at) < JUST_NOW) {
        void queryClient.invalidateQueries({ queryKey: packKey(applicationId) });
      }
      return found;
    },
  });
}

/** The questions in a form that they've copied. Nothing is kept. */
export function useReadForm(applicationId: string) {
  return useMutation({
    mutationFn: (text: string) =>
      call(
        getApi().POST("/applications/{application_id}/form", {
          params: { path: { application_id: applicationId } },
          body: { text },
        }),
      ),
  });
}

export function useAddQuestions(applicationId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (questions: QuestionInput[]) =>
      call(
        getApi().POST("/applications/{application_id}/questions", {
          params: { path: { application_id: applicationId } },
          body: { questions },
        }),
      ),
    onSuccess: (texts, questions) => {
      const asked = new Set(questions.map(({ question }) => question));
      queryClient.setQueryData<WrittenTexts>(textsKey(applicationId), texts);
      queryClient.setQueryData<JobForm>(jobFormKey(applicationId), (known) =>
        known?.form
          ? {
              ...known,
              form: {
                ...known.form,
                fields: known.form.fields.map((field) => (asked.has(field.question) ? { ...field, added: true } : field)),
              },
            }
          : known,
      );
      historyChanged(queryClient, applicationId);
    },
  });
}

/** Where they've asked to stop after the answer that's being written. */
const stopped = new Set<string>();

/** Has one question answered after the other, because the free models take a few at a time. It goes
 * on while people look around in the app, and ends early when no model has time. */
export function useAnswerAll(applicationId: string) {
  const queryClient = useQueryClient();
  const now = (id: string) =>
    queryClient.getQueryData<WrittenTexts>(textsKey(applicationId))?.answers.find((text) => text.id === id);

  const answerOne = (id: string) =>
    new Promise<WrittenText>((done, failed) => {
      follow<WrittenText>(
        call<ReadableStream | null>(
          getApi().POST("/texts/{text_id}/draft", {
            params: { path: { text_id: id } },
            body: { own_words: null },
            parseAs: "stream",
          }),
        ),
        {
          idOf: (text) => text.id,
          onState: (text) => textChanged(queryClient, applicationId, text),
          onEnd: done,
        },
      ).catch(failed);
    });

  return useMutation({
    mutationKey: answerAllKey(applicationId),
    mutationFn: async (ids: string[]) => {
      stopped.delete(applicationId);
      for (const id of ids) {
        const text = now(id);
        if (stopped.has(applicationId)) break;
        // They may have answered it themselves by now.
        if (!text || !canBeWritten(text)) continue;
        const last = await answerOne(id);
        if (last.problem || last.status === "writing") break;
      }
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: textsKey(applicationId) });
      historyChanged(queryClient, applicationId);
    },
  });
}

/** The questions that are being answered one after the other, on whichever page that began, and
 * what went wrong if it couldn't go on. */
export function useAnswering(applicationId: string): { ids: string[]; error: Error | null } {
  const last = useMutationState({
    filters: { mutationKey: answerAllKey(applicationId) },
    select: ({ state }) => state,
  }).at(-1);
  return { ids: last?.status === "pending" ? (last.variables as string[]) : [], error: last?.error ?? null };
}

export function stopAnswering(applicationId: string) {
  stopped.add(applicationId);
}
