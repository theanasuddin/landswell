"use client";

import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { ChevronDown, Mail } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { buttonClasses } from "@/components/ui/button-classes";
import { menuContentClasses, menuItemClasses } from "@/components/ui/menu";
import { useClientValue } from "@/components/ui/use-client-value";
import type { EmailHead } from "@/lib/api/client";
import { useMe } from "@/lib/api/queries";
import { composeHref, likelyMail, MAIL_APPS, type MailApp } from "@/lib/outreach";

const KEY = "landswell-mail";

function remembered(): MailApp | null {
  try {
    const kept = localStorage.getItem(KEY);
    return MAIL_APPS.find(({ value }) => value === kept)?.value ?? null;
  } catch {
    return null;
  }
}

/** Opens the finished email in the person's own mail, where they send it. We never do. */
export function OpenMail({
  email: { to, subject },
  body,
  disabled,
  onOpen,
}: {
  email: EmailHead;
  body: string;
  /** Something in it is in doubt. */
  disabled: boolean;
  onOpen: () => void;
}) {
  const { data: me } = useMe();
  const kept = useClientValue(remembered, null);
  const [picked, setPicked] = useState<MailApp | null>(null);
  // On a phone that's the app they've picked for mail there. Gmail's page for writing is made for computers.
  const onPhone = useClientValue(() => window.matchMedia?.("(pointer: coarse)").matches ?? false, false);
  const app = picked ?? kept ?? (onPhone ? "program" : likelyMail(me?.email));
  const nameOf = (which: MailApp) =>
    which === "program" && onPhone ? "your mail app" : MAIL_APPS.find(({ value }) => value === which)!.label;
  const label = nameOf(app);
  const href = (which: MailApp) => composeHref(which, { to: to?.email ?? null, subject, body, from: me?.email });
  // A mail program opens by itself, and a page in a new tab.
  const inTab = (which: MailApp) => (which === "program" ? {} : { target: "_blank", rel: "noopener noreferrer" });

  function open(which: MailApp) {
    setPicked(which);
    try {
      localStorage.setItem(KEY, which);
    } catch {
      // Next time they pick it again.
    }
    onOpen();
  }

  if (disabled) {
    return (
      <Button size="sm" disabled>
        <Mail aria-hidden="true" />
        Open in {label}
      </Button>
    );
  }
  return (
    <div className="flex">
      <a href={href(app)} {...inTab(app)} onClick={() => open(app)} className={buttonClasses("primary", "sm") + " rounded-r-none!"}>
        <Mail aria-hidden="true" />
        Open in {label}
      </a>
      <DropdownMenu.Root modal={false}>
        <DropdownMenu.Trigger
          aria-label="Open it somewhere else"
          title="Open it somewhere else"
          className={buttonClasses("primary", "sm") + " ml-px rounded-l-none! px-2!"}
        >
          <ChevronDown aria-hidden="true" />
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content align="start" sideOffset={4} collisionPadding={12} className={menuContentClasses}>
            {MAIL_APPS.filter(({ value }) => value !== app).map(({ value }) => (
              <DropdownMenu.Item key={value} className={menuItemClasses} asChild>
                <a href={href(value)} {...inTab(value)} onClick={() => open(value)}>
                  Open in {nameOf(value)}
                </a>
              </DropdownMenu.Item>
            ))}
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
    </div>
  );
}
