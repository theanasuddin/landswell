import type { ReactNode } from "react";

import { CardFrame } from "@/components/sign-in/card-frame";

export default function SignInLayout({ children }: { children: ReactNode }) {
  return <CardFrame>{children}</CardFrame>;
}
