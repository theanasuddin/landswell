import { CheckNote } from "@/components/ui/check-note";
import { Fold } from "@/components/ui/fold";
import type { AdWishes } from "@/lib/api/client";
import { leftToThem } from "@/lib/letters";

function Lines({ wishes }: { wishes: AdWishes }) {
  return (
    <ul className="space-y-2 border-l border-line pl-3 text-sm leading-relaxed text-fg-muted">
      {wishes.say.map((line) => (
        <li key={line} className="[overflow-wrap:anywhere]">
          “{line}”
        </li>
      ))}
    </ul>
  );
}

/** What the ad says about the letter, before one is written: what should be in it, what only the
 * person can answer, and whether it wants no text from a machine. */
export function LetterWishes({ wishes }: { wishes: AdWishes }) {
  const practical = leftToThem(wishes);
  if (!wishes.say.length && !practical && !wishes.by_hand) return null;
  return (
    <div className="space-y-3">
      {wishes.by_hand ? (
        <p>
          <CheckNote className="text-sm!">
            The ad says: “{wishes.by_hand}” So write this one yourself. A draft can only show you what fits the job.
          </CheckNote>
        </p>
      ) : null}
      {wishes.say.length ? (
        <>
          <p className="text-sm font-medium text-fg">What the ad wants to read</p>
          <Lines wishes={wishes} />
        </>
      ) : null}
      {practical ? <p className="text-sm leading-relaxed text-fg-muted">{practical}</p> : null}
    </div>
  );
}

/** The same beside a letter that's there, to hold it against. */
export function WishesToCheck({ wishes }: { wishes: AdWishes }) {
  if (!wishes.say.length) return null;
  return (
    <Fold className="text-sm" label="What the ad wants to read">
      <Lines wishes={wishes} />
    </Fold>
  );
}
