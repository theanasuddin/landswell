"use client";

import { CheckNote } from "@/components/ui/check-note";
import { Problem } from "@/components/ui/problem";
import { Switch } from "@/components/ui/switch";
import type { ModelChoices } from "@/lib/api/client";
import { useLetCompanyRead } from "@/lib/api/models";
import { and, COMPANIES } from "@/lib/models";

/** Who runs the shared models, with a switch for each of them. */
export function Companies({ choices }: { choices: ModelChoices }) {
  const { companies, work } = choices;
  const change = useLetCompanyRead();
  const nobody = companies.every(({ allowed }) => !allowed);
  const onlyOwn = work.every(({ picked }) => picked?.own);
  return (
    <section aria-labelledby="companies-title" className="space-y-4">
      <div className="space-y-1">
        <h3 id="companies-title" className="text-sm font-medium text-fg">
          Who may read your texts
        </h3>
        <p className="text-sm leading-relaxed text-fg-muted">
          These companies run the free models, and none of them trains a model with what it reads. Nothing of yours goes
          to one that you switch off. The others do its work.
        </p>
      </div>
      <ul className="divide-y divide-line border-y border-line">
        {companies.map(({ company, models, allowed }) => {
          const { name, does } = COMPANIES[company];
          const pending = change.isPending && change.variables.company === company;
          return (
            <li key={company} className="py-3.5">
              <Switch
                label={name}
                hint={`${does} ${and(models)}.`}
                checked={pending ? change.variables.allowed : allowed}
                disabled={change.isPending}
                onChange={(event) => change.mutate({ company, allowed: event.target.checked })}
              />
            </li>
          );
        })}
      </ul>
      {nobody && !onlyOwn ? (
        <div role="status">
          <CheckNote className="text-sm!">
            Nobody is left to write for you. Allow one of them, or pick a model of your own for everything above.
          </CheckNote>
        </div>
      ) : null}
      <Problem error={change.error} />
    </section>
  );
}
