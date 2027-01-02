"use client";

import { Check, CircleAlert, CloudOff } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";

import { Dotted } from "@/components/ui/dotted";
import { HairlineFrame } from "@/components/ui/hairline-frame";
import { PulseDot } from "@/components/ui/pulse-dot";
import { momentPhrase } from "@/lib/applications";
import { cn } from "@/lib/cn";
import { publicEnv } from "@/lib/env";
import { minutesAgoLabel } from "@/lib/jobs";
import { dayWords, headline, inAll, LAST, type Service, STATE_WORDS, type Status } from "@/lib/status";

const EVERY = 60_000;

type Seen = { status: Status | null; trouble: "database" | "server" | null };

async function look(): Promise<Seen> {
  try {
    const response = await fetch(`${publicEnv().apiUrl}/status`, { signal: AbortSignal.timeout(20_000) });
    const said: unknown = await response.json();
    if (response.ok) return { status: said as Status, trouble: null };
    const code = (said as { error?: { code?: string } }).error?.code;
    return { status: null, trouble: code === "database_unavailable" ? "database" : "server" };
  } catch {
    return { status: null, trouble: "server" };
  }
}

/** Looks again every minute while someone has it open. */
function useStatus(): Seen {
  const [seen, setSeen] = useState<Seen>({ status: null, trouble: null });
  useEffect(() => {
    let gone = false;
    const again = async () => {
      if (document.hidden) return;
      const found = await look();
      if (!gone) setSeen(found);
    };
    void again();
    const timer = setInterval(() => void again(), EVERY);
    const back = () => void again();
    document.addEventListener("visibilitychange", back);
    return () => {
      gone = true;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", back);
    };
  }, []);
  return seen;
}

const TROUBLE = {
  database: {
    title: "We can't get to our database",
    about: "Nothing works until we do. What you've saved is still there.",
  },
  server: {
    title: "We can't reach our server",
    about: "Check your connection first. If other pages open, it's us. Try again in a few minutes.",
  },
} as const;

export function StatusBoard() {
  const { status, trouble } = useStatus();
  const now = status ? headline(status.services) : null;
  return (
    <div className="space-y-10">
      <div className="relative">
        <HairlineFrame />
        <div role="status" className="flex items-start gap-4 rounded-xl bg-surface/60 p-6 shadow-sm ring-1 ring-line md:p-8">
          {trouble ? (
            <Headline icon={<CloudOff className="size-5 text-warning" />} {...TROUBLE[trouble]} />
          ) : now ? (
            <Headline
              icon={now.state === "fine" ? <PulseDot className="relative size-3" /> : <CircleAlert className="size-5 text-warning" />}
              title={now.title}
              about={now.about}
            />
          ) : (
            <Headline icon={null} title="Having a look" about="This takes a second or two." />
          )}
        </div>
      </div>
      {status ? (
        <section aria-labelledby="parts" className="space-y-4">
          <h2 id="parts" className="text-xl font-semibold tracking-tight">
            Part by part
          </h2>
          <ul className="divide-y divide-line border-y border-line">
            {status.services.map((service) => (
              <Row key={service.key} service={service} now={new Date(status.checked_at)} />
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}

function Headline({ icon, title, about }: { icon: ReactNode; title: string; about: string }) {
  return (
    <>
      {icon ? (
        <span className="flex h-7 shrink-0 items-center" aria-hidden="true">
          {icon}
        </span>
      ) : null}
      <div className="min-w-0 space-y-1">
        <p className="text-xl font-semibold leading-7 tracking-tight">{title}</p>
        <p className="leading-relaxed text-fg-muted">{about}</p>
      </div>
    </>
  );
}

function Row({ service, now }: { service: Service; now: Date }) {
  const { key, name, state, says, worked_at: worked, back_at: back, since } = service;
  const word =
    state === "out" && since ? `Out since ${momentPhrase(since, now).replace(/^on /, "")}` : STATE_WORDS[state];
  return (
    <li className="grid grid-cols-1 gap-x-10 gap-y-4 py-5 md:grid-cols-[minmax(0,1fr)_17rem]">
      <div className="min-w-0 space-y-1">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <h3 className="font-medium">{name}</h3>
          <p
            className={cn(
              "flex items-center gap-1.5 text-sm font-medium",
              state === "fine" ? "text-success" : "text-warning",
            )}
          >
            {state === "fine" ? (
              <Check className="size-4" aria-hidden="true" />
            ) : (
              <CircleAlert className="size-4" aria-hidden="true" />
            )}
            {word}
          </p>
        </div>
        <p className="text-sm leading-relaxed text-fg-muted">{says}</p>
        <Dotted className="text-sm text-fg-muted">
          {worked ? `${LAST[key]} ${minutesAgoLabel(worked, now)}` : null}
          {back ? `Back ${momentPhrase(back, now)}` : null}
        </Dotted>
      </div>
      <Days service={service} />
    </li>
  );
}

/** A bar for each of the last thirty days, filled as far as it worked. */
function Days({ service }: { service: Service }) {
  const [pointedAt, setPointedAt] = useState<number | null>(null);
  const known = service.days.filter((day) => day.share !== null);
  const bad = known.filter((day) => (day.share ?? 1) < 1);
  const all = inAll(service);
  if (!all) return null;
  const pointed = pointedAt === null ? null : service.days[pointedAt];
  return (
    <div className="space-y-2">
      <div className="flex h-8 gap-0.5" aria-hidden="true" onPointerLeave={() => setPointedAt(null)}>
        {service.days.map((day, index) => (
          <span key={day.day} className="flex flex-1 items-stretch" onPointerEnter={() => setPointedAt(index)}>
            <span
              className={cn(
                "flex w-full flex-col justify-end gap-0.5 overflow-hidden rounded-sm",
                day.share === null && "bg-field/40",
              )}
            >
              {day.share === null ? null : (
                <>
                  {day.share < 1 ? <span className="min-h-1 flex-1 bg-warning" /> : null}
                  {day.share > 0 ? (
                    <span
                      className={cn("bg-success", pointedAt === index ? "opacity-100" : "opacity-70")}
                      style={{ height: day.share < 1 ? `${Math.min(day.share * 100, 85)}%` : "100%" }}
                    />
                  ) : null}
                </>
              )}
            </span>
          </span>
        ))}
      </div>
      <p className="text-xs text-fg-muted">
        <span aria-hidden={pointed ? true : undefined}>{pointed ? dayWords(pointed) : `Worked ${all}`}</span>
        {bad.length ? <span className="sr-only">. {bad.map(dayWords).join(". ")}.</span> : null}
      </p>
    </div>
  );
}
