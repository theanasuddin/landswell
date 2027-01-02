import type { ComponentProps } from "react";

import { Input } from "@/components/ui/field";
import { cn } from "@/lib/cn";

/** For the digits from an email or an app. Phones offer to fill them in. */
export function CodeInput({
  onCode,
  className,
  placeholder = "123456",
  ...props
}: Omit<ComponentProps<typeof Input>, "onChange"> & { onCode: (code: string) => void }) {
  return (
    <Input
      {...props}
      type="text"
      inputMode="numeric"
      autoComplete="one-time-code"
      autoCorrect="off"
      spellCheck={false}
      // Some apps show them as "123 456", and people copy them like that.
      maxLength={12}
      placeholder={placeholder}
      onChange={(event) => onCode(event.target.value.replace(/\D/g, ""))}
      className={cn("font-mono text-lg! tracking-[0.3em]", className)}
    />
  );
}
