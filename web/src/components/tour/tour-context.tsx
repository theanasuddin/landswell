"use client";

import dynamic from "next/dynamic";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useMemo, type ReactNode } from "react";

import { useInDemo } from "@/components/demo/use-in-demo";
import { useOpenState } from "@/components/ui/use-open-state";
import { useEndTourOffers } from "@/lib/api/queries";

// Most days nobody takes it, so the pages don't carry it along.
const Tour = dynamic(() => import("./tour").then((module) => module.Tour), { ssr: false });

const TourContext = createContext<{ start: () => void; decline: () => void } | null>(null);

/** Takes someone through the app, from anywhere in it. */
export function TourProvider({ children }: { children: ReactNode }) {
  // The browser's back button leads out of the tour.
  const [open, setOpen] = useOpenState();
  const router = useRouter();
  const pathname = usePathname();
  const inDemo = useInDemo();
  const { mutate: endOffers } = useEndTourOffers();

  const decline = useCallback(() => {
    if (!inDemo) endOffers();
  }, [endOffers, inDemo]);
  const start = useCallback(() => {
    decline();
    if (pathname !== "/today") router.push("/today");
    setOpen(true);
  }, [decline, pathname, router, setOpen]);

  const value = useMemo(() => ({ start, decline }), [start, decline]);
  return (
    <TourContext value={value}>
      {children}
      {open ? <Tour onEnd={() => setOpen(false)} /> : null}
    </TourContext>
  );
}

export function useTour() {
  const value = useContext(TourContext);
  if (!value) throw new Error("useTour must be used inside TourProvider");
  return value;
}
