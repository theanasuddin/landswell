import { beforeEach, describe, expect, it, vi } from "vitest";

import { addPhone, inGroups, phones, signOutElsewhere, turnOff, typeCode } from "./second-step";

const mfa = vi.hoisted(() => ({ listFactors: vi.fn(), challengeAndVerify: vi.fn(), unenroll: vi.fn(), enroll: vi.fn() }));
const auth = vi.hoisted(() => ({ signOut: vi.fn(), refreshSession: vi.fn() }));
vi.mock("@/lib/supabase/client", () => ({ getSupabase: () => ({ auth: { ...auth, mfa } }) }));
vi.mock("@/lib/api/client", () => ({ getApi: vi.fn() }));

const phone = (id: string, status = "verified") => ({ id, status, created_at: "2027-01-02T08:00:00Z" });
const known = (...all: ReturnType<typeof phone>[]) =>
  mfa.listFactors.mockResolvedValue({ data: { all, totp: all.filter((one) => one.status === "verified") }, error: null });

beforeEach(() => {
  vi.resetAllMocks();
  known(phone("a"));
  mfa.challengeAndVerify.mockResolvedValue({ error: null });
  mfa.unenroll.mockResolvedValue({ error: null });
  auth.signOut.mockResolvedValue({ error: null });
});

describe("typing a code", () => {
  it("is right when any of their phones shows it", async () => {
    known(phone("old"), phone("new"));
    mfa.challengeAndVerify.mockResolvedValueOnce({ error: { code: "mfa_verification_failed", status: 422 } });
    await typeCode("123456");
    expect(mfa.challengeAndVerify).toHaveBeenLastCalledWith({ factorId: "new", code: "123456" });
  });

  it.each([
    [{ code: "mfa_verification_failed", status: 422 }, "That code didn't work."],
    [{ code: "over_request_rate_limit", status: 429 }, "That was a lot of tries."],
    [{ status: 0 }, "We can't reach the sign-in service right now."],
  ])("says what went wrong", async (error, words) => {
    mfa.challengeAndVerify.mockResolvedValue({ error });
    await expect(typeCode("000000")).rejects.toThrow(words);
  });

  it("sends whoever isn't signed in to the first step", async () => {
    mfa.listFactors.mockResolvedValue({ data: null, error: { name: "AuthSessionMissingError", status: 400 } });
    await expect(typeCode("123456")).rejects.toThrow("Sign in with your email first.");
  });

  it("doesn't let anyone through without a phone", async () => {
    known();
    await expect(typeCode("000000")).rejects.toThrow("Sign in again.");
  });
});

it("throws away a phone that never showed a code before it adds another", async () => {
  known(phone("a"), phone("half", "unverified"));
  mfa.enroll.mockResolvedValue({
    data: { id: "b", totp: { qr_code: "data:image/svg+xml,", secret: "JBSWY3DP", uri: "otpauth://totp/x" } },
    error: null,
  });
  expect(await addPhone()).toEqual({ id: "b", picture: "data:image/svg+xml,", secret: "JBSWY3DP", link: "otpauth://totp/x" });
  expect(mfa.unenroll).toHaveBeenCalledExactlyOnceWith({ factorId: "half" });
});

it("turns it off on every phone, and takes a token that says so", async () => {
  known(phone("a"), phone("b"));
  await turnOff();
  expect(mfa.unenroll.mock.calls).toEqual([[{ factorId: "a" }], [{ factorId: "b" }]]);
  expect(auth.refreshSession).toHaveBeenCalledOnce();

  auth.refreshSession.mockClear();
  mfa.unenroll.mockResolvedValue({ error: { code: "insufficient_aal", status: 422 } });
  await expect(turnOff()).rejects.toThrow();
  expect(auth.refreshSession).not.toHaveBeenCalled();
});

it("signs out the others and stays in here", async () => {
  await signOutElsewhere();
  expect(auth.signOut).toHaveBeenCalledExactlyOnceWith({ scope: "others" });
});

it("counts phones that work, and shows a key in fours", async () => {
  known(phone("a"), phone("half", "unverified"));
  expect(await phones()).toEqual([{ id: "a", addedAt: "2027-01-02T08:00:00Z" }]);
  expect(inGroups("JBSWY3DPEH")).toBe("JBSW Y3DP EH");
});
