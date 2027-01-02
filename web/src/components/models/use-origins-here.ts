import { useSyncExternalStore } from "react";

import { onKept, originsHere, readKept } from "@/lib/local-models";

/** The programs on this computer that this browser may ask for models: "http://localhost:11434". */
export function useOriginsHere(): string[] {
  return originsHere(useSyncExternalStore(onKept, readKept, () => ""));
}
