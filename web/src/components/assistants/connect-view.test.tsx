import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api/errors";

import { ConnectView } from "./connect-view";

const WISH = {
  client_id: "https://example.com/app.json",
  redirect_uri: "https://example.com/back",
  response_type: "code",
  code_challenge: "abc",
  code_challenge_method: "S256",
  state: "x",
};
const { asked, answer, address, demo } = vi.hoisted(() => ({
  asked: { data: undefined as object | undefined, error: null as unknown, of: vi.fn() },
  answer: { mutate: vi.fn(), isPending: false, isSuccess: false, variables: undefined as object | undefined, error: null },
  address: { search: "" },
  demo: { on: false },
}));
vi.mock("@/lib/api/assistants", () => ({
  useWhoAsks: (wish: unknown) => {
    asked.of(wish);
    return asked;
  },
  useAnswerAssistant: () => answer,
}));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(address.search) }));
vi.mock("@/components/demo/use-in-demo", () => ({ useInDemo: () => demo.on }));

beforeEach(() => {
  vi.clearAllMocks();
  address.search = new URLSearchParams(WISH).toString();
  demo.on = false;
  Object.assign(asked, { data: { name: "Helper", place: "example.com", to_change: true }, error: null });
  Object.assign(answer, { isPending: false, isSuccess: false, variables: undefined });
});
afterEach(cleanup);

const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

describe("Whether an app may come in", () => {
  it("says who asks and where it takes them", () => {
    render(<ConnectView />);
    expect(asked.of).toHaveBeenCalledWith(WISH);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Let Helper use Landswell?");
    expect(screen.getByText("example.com")).toBeTruthy();
  });

  it("knows a program on their computer", () => {
    asked.data = { name: "Editor", place: null, to_change: true };
    render(<ConnectView />);
    expect(screen.getByText("a program on this computer")).toBeTruthy();
  });

  it("lets it in to look and to change things", () => {
    render(<ConnectView />);
    press("Let it in");
    expect(answer.mutate.mock.calls[0][0]).toEqual({ ...WISH, let_in: true, may_change: true });
  });

  it("lets it in only to look", () => {
    render(<ConnectView />);
    fireEvent.click(screen.getByRole("switch", { name: "It can also put things on your board" }));
    press("Let it in");
    expect(answer.mutate.mock.calls[0][0]).toMatchObject({ let_in: true, may_change: false });
  });

  it("has no switch for one that only wants to look", () => {
    asked.data = { name: "Helper", place: "example.com", to_change: false };
    render(<ConnectView />);
    expect(screen.queryByRole("switch")).toBeNull();
    press("Let it in");
    expect(answer.mutate.mock.calls[0][0]).toMatchObject({ may_change: false });
  });

  it("takes a no", () => {
    render(<ConnectView />);
    press("No, go back");
    expect(answer.mutate.mock.calls[0][0]).toMatchObject({ let_in: false, may_change: false });
  });

  it("says what comes next", () => {
    Object.assign(answer, { isSuccess: true, variables: { let_in: true } });
    render(<ConnectView />);
    expect(screen.getByRole("status").textContent).toBe("Taking you back to example.com.");
  });

  it("sends nobody to a wrong address", () => {
    Object.assign(asked, { data: undefined, error: new ApiError(422, "wrong_app", "That isn't safe.") });
    render(<ConnectView />);
    expect(screen.getByText("That isn't safe.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Let it in" })).toBeNull();
  });

  it("helps someone who came by themselves", () => {
    address.search = "";
    asked.data = undefined;
    render(<ConnectView />);
    expect(screen.getByRole("link", { name: "See how it's done" }).getAttribute("href")).toBe("/settings#assistants");
  });

  it("asks nothing in the demo", () => {
    demo.on = true;
    render(<ConnectView />);
    expect(asked.of).toHaveBeenCalledWith(null);
    expect(screen.getByRole("button", { name: "Leave the demo and go on" })).toBeTruthy();
  });
});
