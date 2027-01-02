import type { Metadata } from "next";

import { PublicFrame } from "@/components/public/frame";
import { StatusBoard } from "@/components/status/board";

export const metadata: Metadata = {
  title: "Status",
  description: "Whether every part of Landswell works right now, and how it went in the last 30 days.",
};

export default function StatusPage() {
  return (
    <PublicFrame here="/status" width="text">
      <div className="space-y-8 pb-20 pt-8">
        <h1 className="text-3xl font-bold tracking-tight md:text-4xl">Does everything work?</h1>
        <StatusBoard />
      </div>
    </PublicFrame>
  );
}
