"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";

import { canPick } from "@/components/today/setup-checklist";
import { Button } from "@/components/ui/button";
import { useMe, useProfile } from "@/lib/api/queries";

import { lightOn, placeCard, scrollFor, type Box, type Point, type Size } from "./place";
import { stopsFor } from "./stops";

/** How often it looks where things are. Pages fill up while someone reads the card. */
const EVERY = 120;
/** After this long it goes on without something to point at. */
const PATIENCE = 4_000;

/** The first of them that someone can see. Pages that they've left are still there, but hidden. */
function find(targets: string[]): HTMLElement | null {
  for (const target of targets) {
    for (const element of document.querySelectorAll<HTMLElement>(target)) {
      if (element.closest("[role=dialog]")) continue;
      const { width, height } = element.getBoundingClientRect();
      if (width && height) return element;
    }
  }
  return null;
}

const boxOf = ({ top, left, width, height }: DOMRect): Box => ({ top, left, width, height });

type Places = { light: Box | null; card: Point };

/** Goes from page to page with a card, and puts a light on what the card is about. */
export function Tour({ onEnd }: { onEnd: () => void }) {
  const router = useRouter();
  const pathname = usePathname();
  const me = useMe().data;
  const profile = useProfile().data;
  const ready = Boolean(me && profile && canPick(profile, me.preferences));
  const stops = useMemo(() => stopsFor(ready), [ready]);
  const [at, setAt] = useState(0);
  const [places, setPlaces] = useState<Places | null>(null);
  const card = useRef<HTMLDivElement>(null);
  const next = useRef<HTMLButtonElement>(null);

  const stop = stops[at];
  const last = at === stops.length - 1;
  const here = pathname === stop.path;

  useEffect(() => {
    for (const path of new Set(stops.map((each) => each.path))) router.prefetch(path);
  }, [router, stops]);

  useEffect(() => {
    const since = Date.now();
    // From then on the page stays where they've moved it. Before, what loads can push things away.
    let byHand = false;
    const takeOver = () => {
      byHand = true;
    };

    function look() {
      if (!card.current) return;
      const { offsetWidth: width, offsetHeight: height } = card.current;
      const size: Size = { width, height };
      const screen: Size = { width: document.documentElement.clientWidth, height: window.innerHeight };
      const target = here ? find(stop.targets) : null;
      if (target && !byHand) {
        const top = scrollFor(boxOf(target.getBoundingClientRect()), size, screen);
        if (top) window.scrollBy({ top, behavior: "instant" });
      }
      const light = target && lightOn(boxOf(target.getBoundingClientRect()), size, screen);
      setPlaces((before) => {
        // While the next page is on its way, the card stays where it is.
        const waiting = !target && before && Date.now() - since < PATIENCE;
        const now = { light, card: waiting ? before.card : placeCard(light, size, screen) };
        return JSON.stringify(now) === JSON.stringify(before) ? before : now;
      });
    }

    look();
    const timer = setInterval(look, EVERY);
    window.addEventListener("scroll", look, { passive: true });
    window.addEventListener("resize", look);
    window.addEventListener("wheel", takeOver, { passive: true });
    window.addEventListener("touchmove", takeOver, { passive: true });
    return () => {
      clearInterval(timer);
      window.removeEventListener("wheel", takeOver);
      window.removeEventListener("touchmove", takeOver);
      window.removeEventListener("scroll", look);
      window.removeEventListener("resize", look);
    };
  }, [here, stop]);

  function go(to: number) {
    if (!stops[to]) return;
    setAt(to);
    // In place of the stop before, so the back button leads to where they came from.
    if (stops[to].path !== pathname) router.replace(stops[to].path);
  }

  function finish() {
    onEnd();
    router.replace(ready ? "/today" : "/documents#upload");
  }

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === "ArrowRight" && !last) go(at + 1);
    if (event.key === "ArrowLeft") go(at - 1);
  }

  const light = places?.light;
  return (
    <Dialog.Root open onOpenChange={(open) => (open ? null : onEnd())}>
      <Dialog.Portal>
        {light ? (
          <div
            data-testid="light"
            aria-hidden="true"
            className="pointer-events-none fixed z-50 rounded-xl shadow-[0_0_0_200vmax_rgb(0_0_0/0.6)] outline-2 outline-hue transition-[top,left,width,height] duration-200 motion-reduce:transition-none"
            style={light}
          />
        ) : (
          <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-50 bg-black/60" />
        )}
        <Dialog.Content
          ref={card}
          onKeyDown={onKeyDown}
          // A press beside the card shouldn't end it by accident.
          onInteractOutside={(event) => event.preventDefault()}
          onOpenAutoFocus={(event) => {
            event.preventDefault();
            next.current?.focus();
          }}
          className="fixed z-50 w-[min(23rem,calc(100vw-1.5rem))] rounded-xl bg-fill p-5 shadow-2xl ring-1 ring-line transition-[top,left] duration-200 motion-reduce:transition-none"
          style={places?.card ?? { top: 0, left: 0, opacity: 0 }}
        >
          <div aria-live="polite" className="space-y-1.5">
            <p className="font-mono text-xs tabular-nums text-fg-muted">
              {at + 1} of {stops.length}
            </p>
            <Dialog.Title className="pr-8 text-lg font-semibold leading-tight text-fg">{stop.title}</Dialog.Title>
            <Dialog.Description className="text-sm leading-relaxed text-fg-muted">{stop.body}</Dialog.Description>
          </div>
          <div className="mt-5 flex items-center justify-between gap-3">
            {at ? (
              <Button variant="ghost" size="sm" className="-ml-3" onClick={() => go(at - 1)}>
                Back
              </Button>
            ) : null}
            <Button ref={next} size="sm" className="ml-auto" onClick={() => (last ? finish() : go(at + 1))}>
              {last ? (ready ? "Done" : "Start with your CV") : "Next"}
            </Button>
          </div>
          <Dialog.Close className="absolute right-3 top-3 rounded-md p-1.5 text-fg-muted hover:bg-surface hover:text-fg">
            <X className="size-4" aria-hidden="true" />
            <span className="sr-only">End the tour</span>
          </Dialog.Close>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
