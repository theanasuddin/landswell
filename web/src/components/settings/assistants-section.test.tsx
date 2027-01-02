import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api/errors";

import { AssistantsSection } from "./assistants-section";

const ADDRESS = "https://app.example.com/mcp";
const HELPER = {
  id: "5b0f6a1e-0000-4000-8000-000000000001",
  name: "Helper",
  place: "example.com",
  may_change: true,
  connected_at: new Date().toISOString(),
  used_at: new Date().toISOString(),
};
const { there, away } = vi.hoisted(() => ({
  there: { data: undefined as object | undefined, error: null as unknown, refetch: vi.fn() },
  away: { mutate: vi.fn(), isPending: false, error: null, reset: vi.fn() },
}));
vi.mock("@/lib/api/assistants", () => ({ useAssistants: () => there, useSendAssistantAway: () => away }));

beforeEach(() => {
  vi.clearAllMocks();
  Object.assign(there, { data: { address: ADDRESS, connected: [HELPER] }, error: null });
});
afterEach(cleanup);

describe("Using Landswell from another app", () => {
  it("gives the address for each of them", () => {
    render(<AssistantsSection inDemo={false} />);
    expect(screen.getByText(ADDRESS)).toBeTruthy();
    expect(screen.getByRole("link", { name: /^the connectors in Claude/ })).toBeTruthy();
    fireEvent.click(screen.getByRole("radio", { name: "ChatGPT" }));
    expect(screen.getByText(ADDRESS)).toBeTruthy();
    expect(screen.getByRole("link", { name: /^the plugins in ChatGPT/ })).toBeTruthy();
    fireEvent.click(screen.getByRole("radio", { name: "Another app" }));
    expect(screen.getByText(`claude mcp add --transport http landswell ${ADDRESS}`)).toBeTruthy();
  });

  it("says who's connected and what they may do", () => {
    render(<AssistantsSection inDemo={false} />);
    const list = screen.getByRole("list", { name: "Connected apps" });
    expect(within(list).getByText(/^Can look, and put things on your board\. From example\.com, connected today at/)).toBeTruthy();
  });

  it("sends one away after asking", () => {
    render(<AssistantsSection inDemo={false} />);
    fireEvent.click(screen.getByRole("button", { name: /^Disconnect ?Helper$/ }));
    const dialog = screen.getByRole("dialog", { name: "Disconnect Helper?" });
    expect(away.mutate).not.toHaveBeenCalled();
    fireEvent.click(within(dialog).getByRole("button", { name: "Disconnect" }));
    expect(away.mutate.mock.calls[0][0]).toBe(HELPER.id);
  });

  it("has no list before there's one", () => {
    there.data = { address: ADDRESS, connected: [] };
    render(<AssistantsSection inDemo={false} />);
    expect(screen.queryByRole("list", { name: "Connected apps" })).toBeNull();
  });

  it("can try again", () => {
    Object.assign(there, { data: undefined, error: new ApiError(503, "busy", "Not now.") });
    render(<AssistantsSection inDemo={false} />);
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(there.refetch).toHaveBeenCalledOnce();
  });

  it("only tells about it in the demo", () => {
    render(<AssistantsSection inDemo />);
    expect(screen.queryByText(ADDRESS)).toBeNull();
  });
});
