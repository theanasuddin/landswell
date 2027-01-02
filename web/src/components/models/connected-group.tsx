"use client";

import { Command } from "cmdk";

import { Skeleton } from "@/components/ui/skeleton";
import type { ModelConnection } from "@/lib/api/client";
import { messageOf } from "@/lib/api/errors";
import { useConnectedModels } from "@/lib/api/models";
import { isHere } from "@/lib/local-models";
import { through } from "@/lib/models";

import { groupClasses, ModelRow } from "./model-row";
import { useOriginsHere } from "./use-origins-here";

/** What one of their accounts has. Whoever knows the name of a model that isn't in its list can ask for
 * it by that. */
export function ConnectedGroup({
  connection,
  typed,
  chosen,
  pending,
  atFirst = 5,
  onPick,
}: {
  connection: ModelConnection;
  /** What they're looking for. */
  typed: string;
  /** The names of the model they have now, and of the one that's being asked. */
  chosen: string | null;
  pending: string | null;
  /** So many of them, until someone looks for a name. */
  atFirst?: number;
  onPick: (name: string) => void;
}) {
  const origins = useOriginsHere();
  const away = isHere(connection.address) && !origins.includes(new URL(connection.address).origin);
  const { data, error, isLoading } = useConnectedModels(connection, !away);
  const words = typed.trim();
  const models = data?.models ?? [];
  const strongest = models.find(({ name }) => name === data?.strongest)?.strength;
  // The strong ones first. Those that nobody has measured come after them, the newest first as they came.
  const inOrder = [...models].sort((one, other) => (other.strength ?? 0) - (one.strength ?? 0));
  const shown = words ? inOrder : inOrder.filter(({ name }, at) => at < atFirst || name === chosen);
  const isThere = models.some(({ name }) => name === words);
  const said = away
    ? "You connected it in another browser. Open Landswell there to pick one of its models."
    : error
      ? messageOf(error)
      : data && !models.length
        ? connection.provider === "azure"
          ? "Type the name you gave your deployment in the field above."
          : "It doesn't say which models it has. Type a name in the field above."
        : null;

  return (
    <Command.Group heading={through(connection)} className={groupClasses}>
      {isLoading ? (
        <div className="space-y-2 px-3 py-1" aria-hidden="true">
          <Skeleton className="h-11 rounded-lg" />
          <Skeleton className="h-11 rounded-lg" />
        </div>
      ) : null}
      {said ? <p className="px-3 pb-2 text-sm leading-relaxed text-fg-muted">{said}</p> : null}
      {shown.map(({ name, title, strength }) => (
        <ModelRow
          key={name}
          value={`${connection.id} ${name}`}
          title={title}
          about={title === name ? undefined : name}
          mark={name === data?.strongest ? "Strongest there" : undefined}
          strength={strength && strongest ? { number: strength, share: strength / strongest } : undefined}
          words={[name, connection.name]}
          chosen={name === chosen}
          pending={name === pending}
          onPick={() => onPick(name)}
        />
      ))}
      {shown.length < inOrder.length && !words ? (
        <p className="px-3 py-1.5 text-xs text-fg-muted">
          {inOrder.length - shown.length} more. Type a part of a name to find them.
        </p>
      ) : null}
      {words && !isThere && !error && !away ? (
        <ModelRow
          value={`${connection.id} typed`}
          title={words}
          about={`Ask ${connection.name} for a model of this name`}
          words={[words]}
          chosen={words === chosen}
          pending={words === pending}
          onPick={() => onPick(words)}
        />
      ) : null}
    </Command.Group>
  );
}
