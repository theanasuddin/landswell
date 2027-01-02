"use client";

import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { ApiError } from "@/lib/api/errors";
import { askAnewAfterChanges } from "@/lib/api/fresh";
import { leaveWhenOver } from "@/lib/session-end";

function shouldRetry(failureCount: number, error: unknown): boolean {
  // Retrying won't fix a request the API rejected. Network blips and 5xx get two more tries.
  if (error instanceof ApiError && error.status >= 400 && error.status < 500) return false;
  return failureCount < 2;
}

function newClient(): QueryClient {
  const queryCache = new QueryCache({ onError: leaveWhenOver });
  askAnewAfterChanges(queryCache);
  return new QueryClient({
    queryCache,
    mutationCache: new MutationCache({ onError: leaveWhenOver }),
    defaultOptions: {
      queries: { staleTime: 30_000, retry: shouldRetry, refetchOnWindowFocus: false },
      mutations: { retry: false },
    },
  });
}

export function QueryProvider({ children }: { children: ReactNode }) {
  const [client] = useState(newClient);
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
