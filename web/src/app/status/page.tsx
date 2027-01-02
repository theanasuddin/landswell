import type { Metadata } from "next";

import { Logo } from "@/components/brand/logo";
import { StatusBoard } from "@/components/status/board";
import { ThemeMenu } from "@/components/theme/theme-menu";
import { Glow } from "@/components/ui/glow";

export const metadata: Metadata = {
  title: "Status",
  description: "Whether every part of Landswell works right now, and how it went in the last 30 days.",
};

export default function StatusPage() {
  return (
    <div className="relative isolate min-h-dvh overflow-x-clip">
      <Glow />
      <header className="mx-auto flex max-w-3xl items-center justify-between px-5 py-6 md:px-10">
        <Logo />
        <ThemeMenu align="end" />
      </header>
      <main className="mx-auto max-w-3xl space-y-8 px-5 pb-24 pt-6 md:px-10">
        <h1 className="text-3xl font-bold tracking-tight md:text-4xl">Does everything work?</h1>
        <StatusBoard />
      </main>
    </div>
  );
}
