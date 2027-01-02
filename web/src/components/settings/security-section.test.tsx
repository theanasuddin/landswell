import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api/errors";

import { SecuritySection } from "./security-section";

const step = vi.hoisted(() => ({
  phones: vi.fn(),
  spareCodeMadeAt: vi.fn(),
  addPhone: vi.fn(),
  provePhone: vi.fn(),
  dropPhone: vi.fn(),
  newSpareCode: vi.fn(),
  turnOff: vi.fn(),
  signOutElsewhere: vi.fn(),
  inGroups: (secret: string) => secret,
}));
vi.mock("@/lib/second-step", () => step);

const PHONE = { id: "a", addedAt: "2026-12-22T12:05:00Z" };

beforeEach(() => {
  vi.resetAllMocks();
  step.phones.mockResolvedValue([]);
  step.spareCodeMadeAt.mockResolvedValue("2026-12-22T12:06:00Z");
  step.addPhone.mockResolvedValue({ id: "a", picture: "data:,", secret: "JBSWY3DP", link: "otpauth://totp/x" });
  step.provePhone.mockResolvedValue(undefined);
  step.newSpareCode.mockResolvedValue("ABCD-EFGH-JKMN-PQRS");
  step.turnOff.mockResolvedValue(undefined);
  step.signOutElsewhere.mockResolvedValue(undefined);
});
afterEach(cleanup);

const open = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <SecuritySection />
    </QueryClientProvider>,
  );
const press = async (name: string) => fireEvent.click(await screen.findByRole("button", { name }));
const inDialog = (name: string) => within(screen.getByRole("dialog")).getByRole("button", { name });

it("turns on once the phone has shown a code, and hands over a spare one", async () => {
  step.provePhone.mockRejectedValueOnce(new ApiError(422, "second_step_failed", "That code didn't work."));
  open();
  await press("Turn on");
  const field = await screen.findByLabelText("2. Type the code it shows");
  fireEvent.change(field, { target: { value: "000000" } });
  fireEvent.click(inDialog("Turn on"));
  expect(await screen.findByText("That code didn't work.")).toBeTruthy();
  expect(step.newSpareCode).not.toHaveBeenCalled();

  fireEvent.change(field, { target: { value: "123 456" } });
  fireEvent.click(inDialog("Turn on"));
  expect(await screen.findByText("ABCD-EFGH-JKMN-PQRS")).toBeTruthy();
  expect(step.provePhone).toHaveBeenLastCalledWith("a", "123456");
  expect([step.addPhone, step.newSpareCode].map((each) => each.mock.calls.length)).toEqual([1, 1]);

  step.phones.mockResolvedValue([PHONE]);
  await press("I've kept it");
  expect(await screen.findByText(/^since 22 Dec/)).toBeTruthy();
});

it("leaves no phone behind when they change their mind", async () => {
  open();
  await press("Turn on");
  await screen.findByLabelText("2. Type the code it shows");
  await press("Cancel");
  await waitFor(() => expect(step.dropPhone).toHaveBeenCalledExactlyOnceWith("a"));
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("turns off after a question", async () => {
  step.phones.mockResolvedValue([PHONE]);
  open();
  await press("Turn off");
  expect(step.turnOff).not.toHaveBeenCalled();
  step.phones.mockResolvedValue([]);
  fireEvent.click(inDialog("Turn off"));
  expect(await screen.findByRole("button", { name: "Turn on" })).toBeTruthy();
  expect(step.turnOff).toHaveBeenCalledOnce();
});

it("shows a new spare code once", async () => {
  step.phones.mockResolvedValue([PHONE]);
  step.spareCodeMadeAt.mockResolvedValue(null);
  open();
  expect(await screen.findByText(/You have no spare code yet/)).toBeTruthy();
  await press("New spare code");
  fireEvent.click(inDialog("Make a new one"));
  expect(await screen.findByText("ABCD-EFGH-JKMN-PQRS")).toBeTruthy();
  await press("I've kept it");
  await waitFor(() => expect(screen.queryByText("ABCD-EFGH-JKMN-PQRS")).toBeNull());
});

it("signs out the other devices", async () => {
  open();
  await press("Sign out everywhere else");
  expect(await screen.findByText("Done. You're only signed in here.")).toBeTruthy();
  expect(step.signOutElsewhere).toHaveBeenCalledOnce();
});

it("says so when the sign-in service is out", async () => {
  step.phones.mockRejectedValue(new ApiError(422, "second_step_failed", "We can't reach the sign-in service right now."));
  open();
  expect(await screen.findByText("We can't reach the sign-in service right now.")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Turn on" })).toBeNull();
});
