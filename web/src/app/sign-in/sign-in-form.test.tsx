import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SignInForm } from "./sign-in-form";

const askSupabase = vi.fn();
const verifyOtp = vi.fn();
const post = vi.fn();
const params = vi.hoisted(() => ({ now: "" }));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(params.now) }));
vi.mock("@/lib/env", () => ({ publicEnv: () => ({ githubSignIn: false }) }));
vi.mock("@/lib/supabase/client", () => ({ getSupabase: () => ({ auth: { signInWithOtp: askSupabase, verifyOtp } }) }));
vi.mock("@/lib/api/client", () => ({ getApi: () => ({ POST: post }) }));

const refused = (code: string, status = 422) => ({ error: { code, status } });
const SENT = { error: null };

function send(address = "late@example.com") {
  render(<SignInForm />);
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: address } });
  fireEvent.click(screen.getByRole("button", { name: "Email me a sign-in link" }));
}

beforeEach(() => {
  vi.resetAllMocks();
  params.now = "";
  post.mockResolvedValue({ response: new Response(null, { status: 204 }) });
});
afterEach(cleanup);

describe("SignInForm", () => {
  it("renews an invitation that has run out, and then asks again", async () => {
    askSupabase.mockResolvedValueOnce(refused("signup_disabled")).mockResolvedValueOnce(SENT);
    send(" late@example.com ");
    expect(await screen.findByText("Check your inbox")).toBeTruthy();
    expect(post).toHaveBeenCalledExactlyOnceWith("/invitations/renew", { body: { email: "late@example.com" } });
    expect(askSupabase).toHaveBeenCalledTimes(2);
    expect(askSupabase.mock.lastCall![0].options.shouldCreateUser).toBe(false);
  });

  it("doesn't promise a link that nobody sends", async () => {
    askSupabase.mockResolvedValue(refused("signup_disabled"));
    send();
    expect((await screen.findByRole("alert")).textContent).toContain("We couldn't renew your invite.");
    cleanup();

    post.mockRejectedValue(new TypeError("Failed to fetch"));
    send();
    expect((await screen.findByRole("alert")).textContent).toContain("We couldn't send the link just now.");
  });

  it("says the same to a stranger, and asks nothing else", async () => {
    askSupabase.mockResolvedValue(refused("otp_disabled"));
    send("stranger@example.com");
    expect(await screen.findByText("Check your inbox")).toBeTruthy();
    expect(askSupabase).toHaveBeenCalledOnce();
    expect(post).not.toHaveBeenCalled();
  });

  describe("the code from the email", () => {
    const assign = vi.fn();
    beforeEach(() => {
      vi.stubGlobal("location", { assign, origin: "https://landswell.example" });
      askSupabase.mockResolvedValue(SENT);
    });
    afterEach(() => vi.unstubAllGlobals());

    async function type(code: string) {
      fireEvent.change(await screen.findByLabelText("Code from the email"), { target: { value: code } });
      fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    }

    it("signs in where the link would open somewhere else", async () => {
      params.now = "next=%2Fjobs%3Fq%3Dpython";
      verifyOtp.mockResolvedValue({ data: { user: { factors: [] } }, error: null });
      send(" me@example.com ");
      await type("123 456");
      await waitFor(() => expect(assign).toHaveBeenCalledExactlyOnceWith("/jobs?q=python"));
      expect(verifyOtp).toHaveBeenCalledExactlyOnceWith({ email: "me@example.com", token: "123456", type: "email" });
    });

    it("leads on to the code from the phone", async () => {
      verifyOtp.mockResolvedValue({
        data: { user: { factors: [{ factor_type: "totp", status: "verified" }] } },
        error: null,
      });
      send();
      await type("123456");
      await waitFor(() => expect(assign).toHaveBeenCalledExactlyOnceWith("/sign-in/code?next=%2Ftoday"));
    });

    it.each([
      ["otp_expired", 403, "That code is wrong, too old or already used."],
      ["over_request_rate_limit", 429, "That was a lot of tries."],
      ["unexpected_failure", 500, "We couldn't check the code just now."],
    ])("says what's wrong after %s", async (code, status, words) => {
      verifyOtp.mockResolvedValue({ data: { user: null }, ...refused(code, status) });
      send();
      await type("000000");
      expect(await screen.findByText(words, { exact: false })).toBeTruthy();
      expect(assign).not.toHaveBeenCalled();
    });
  });

  it("tells them what to do when the link in an invite is too old", () => {
    params.now = "error=invite_expired";
    render(<SignInForm />);
    expect(screen.getByRole("alert").textContent).toContain("Type the email address it went to");
  });
});
