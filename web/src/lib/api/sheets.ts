import { keepPreviousData, useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { getApi, type SheetInput, type SheetNewInput, type SheetPage } from "./client";
import { putAlong } from "./attachments";
import { call } from "./errors";
import { download, type FileFormat } from "./files";
import { packsKey, preparationsKey, sheetKey, sheetPagesKey, sheetsKey } from "./keys";

const pathOf = (sheet_id: string) => ({ path: { sheet_id } });

/** What they made here besides a CV and letters, with what they worked on last in front. */
export function useSheets(wanted = true) {
  return useQuery({ queryKey: sheetsKey, queryFn: () => call(getApi().GET("/sheets")), enabled: wanted });
}

export function useSheet(id: string) {
  return useQuery({
    queryKey: sheetKey(id),
    queryFn: () => call(getApi().GET("/sheets/{sheet_id}", { params: pathOf(id) })),
  });
}

/** What it looks like. The last pages stay until the new ones are there. */
export function useSheetPages({ id, is_empty }: Pick<SheetPage, "id" | "is_empty">) {
  return useQuery({
    queryKey: sheetPagesKey(id),
    queryFn: () => call(getApi().GET("/sheets/{sheet_id}/pages", { params: pathOf(id) })),
    enabled: !is_empty,
    placeholderData: keepPreviousData,
  });
}

/** It goes along with applications, and to interviews. */
function listChanged(queryClient: QueryClient) {
  void queryClient.invalidateQueries({ queryKey: sheetsKey, exact: true });
  void queryClient.invalidateQueries({ queryKey: packsKey });
  void queryClient.invalidateQueries({ queryKey: preparationsKey });
}

function sheetChanged(queryClient: QueryClient, sheet: SheetPage) {
  queryClient.setQueryData(sheetKey(sheet.id), sheet);
  void queryClient.invalidateQueries({ queryKey: sheetPagesKey(sheet.id) });
  listChanged(queryClient);
}

/** A new one. With `along`, the application it goes with, even if it's good for others too. */
export function useMakeSheet() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ along, ...body }: SheetNewInput & { along?: string }) => {
      const sheet = await call(getApi().POST("/sheets", { body }));
      if (along) await putAlong(queryClient, along, [sheet.id]);
      return sheet;
    },
    onSuccess: (sheet) => sheetChanged(queryClient, sheet),
  });
}

export function useSaveSheet(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: SheetInput) => call(getApi().PUT("/sheets/{sheet_id}", { params: pathOf(id), body })),
    onSuccess: (sheet) => sheetChanged(queryClient, sheet),
  });
}

export function useDeleteSheet() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      await call(getApi().DELETE("/sheets/{sheet_id}", { params: pathOf(id) }));
      // Its page may still be open, and would ask for it again.
      queryClient.removeQueries({ queryKey: sheetKey(id) });
      queryClient.removeQueries({ queryKey: sheetPagesKey(id) });
    },
    onSettled: () => listChanged(queryClient),
  });
}

export function useDownloadSheet(id: string) {
  return useMutation({
    mutationFn: (format: FileFormat) =>
      download(
        getApi().GET("/sheets/{sheet_id}/file/{format}", {
          params: { path: { sheet_id: id, format } },
          parseAs: "blob",
        }),
      ),
  });
}
