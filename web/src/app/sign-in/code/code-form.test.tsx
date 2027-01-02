import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api/errors";

import { CodeForm } from "./code-form";

const params = vi.hoisted(() => ({ now: "" }));
const step = vi.hoisted(() => ({ typeCode: vi.fn(), enterWithSpareCode: vi.fn() }));
const signOut = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(params.now) }));
vi.mock("@/lib/second-step", () => step);
vi.mock("@/lib/auth", () => ({ signOut }));

const assign = vi.fn();
beforeEach(() => {
  vi.resetAllMocks();
  params.now = "next=%2Fjobs%3Fq%3Dpython";
  vi.stubGlobal("location", { assign });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

describe("the code from the phone", () => {
  it("leads to the page they wanted", async () => {
    render(<CodeForm />);
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Sign in" }).disabled).toBe(true);
    type("Code from your phone", "123 456");
    press("Sign in");
    await waitFor(() => expect(assign).toHaveBeenCalledExactlyOnceWith("/jobs?q=python"));
    expect(step.typeCode).toHaveBeenCalledExactlyOnceWith("123456");
  });

  it("stays when it's wrong, and lets them try again", async () => {
    step.typeCode.mockRejectedValueOnce(new ApiError(422, "second_step_failed", "That code didn't work."));
    render(<CodeForm />);
    type("Code from your phone", "000000");
    press("Sign in");
    expect(await screen.findByText("That code didn't work.")).toBeTruthy();
    expect(assign).not.toHaveBeenCalled();
    press("Sign in");
    await waitFor(() => expect(assign).toHaveBeenCalledOnce());
  });

  it("goes nowhere else", async () => {
    params.now = "next=https%3A%2F%2Fevil.example";
    render(<CodeForm />);
    type("Code from your phone", "123456");
    press("Sign in");
    await waitFor(() => expect(assign).toHaveBeenCalledExactlyOnceWith("/today"));
  });

  it("lets someone leave", () => {
    render(<CodeForm />);
    press("Sign out");
    expect(signOut).toHaveBeenCalledOnce();
  });
});

it("takes the spare code when the phone is gone", async () => {
  render(<CodeForm />);
  press("I don't have my phone");
  // What happens then is said before they use it up.
  expect(screen.getByText(/works once, turns the second step off, and signs you out/)).toBeTruthy();
  type("Your spare code", "abcd efgh jkmn pqrs");
  press("Sign in without the phone");
  await waitFor(() => expect(assign).toHaveBeenCalledExactlyOnceWith("/jobs?q=python"));
  expect(step.enterWithSpareCode).toHaveBeenCalledExactlyOnceWith("abcd efgh jkmn pqrs");
});
