import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Status } from "@/lib/status";

import { StatusBoard } from "./board";

vi.mock("@/lib/env", () => ({ publicEnv: () => ({ apiUrl: "https://api.example" }) }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const answers = (status: number, body: unknown) =>
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(typeof body === "string" ? body : JSON.stringify(body), { status })),
  );

const STATUS: Status = {
  checked_at: "2027-01-14T12:05:00Z",
  services: [
    {
      key: "scheduler",
      name: "The scheduler",
      state: "fine",
      says: "It reads job boards and sends emails, every minute.",
      worked_at: "2027-01-14T12:04:00Z",
      back_at: null,
      since: null,
      days: [
        { day: "2027-01-13", share: 0.5 },
        { day: "2027-01-14", share: 1 },
      ],
    },
    {
      key: "emails",
      name: "Emails",
      state: "out",
      says: "The last one didn't go out. We'll try again.",
      worked_at: "2027-01-14T09:05:00Z",
      back_at: null,
      since: "2027-01-14T09:05:00Z",
      days: [{ day: "2027-01-14", share: 0.7 }],
    },
  ],
};

describe("the status page", () => {
  it("says what's out and since when", async () => {
    answers(200, STATUS);
    render(<StatusBoard />);
    expect(await screen.findByText("Not everything works right now")).toBeTruthy();
    expect(screen.getByText(/^Out since today at \d\d:05$/)).toBeTruthy();
    expect(screen.getByText("Last round a minute ago")).toBeTruthy();
    expect(screen.getByText("Last one sent 3 hours ago")).toBeTruthy();
    expect(screen.getByText("Worked 75% of the time in 2 days")).toBeTruthy();
    // For those who can't see the bars.
    expect(screen.getByText(/13 January: worked 50% of the time/)).toBeTruthy();
  });

  it("tells a missing database from a server that doesn't answer", async () => {
    answers(503, { error: { code: "database_unavailable", message: "…" } });
    const { unmount } = render(<StatusBoard />);
    expect(await screen.findByText("We can't get to our database")).toBeTruthy();
    unmount();
    answers(502, "<h1>Bad gateway</h1>");
    render(<StatusBoard />);
    expect(await screen.findByText("We can't reach our server")).toBeTruthy();
  });
});
