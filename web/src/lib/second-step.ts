import { getApi } from "@/lib/api/client";
import { ApiError, call } from "@/lib/api/errors";
import { getSupabase } from "@/lib/supabase/client";

// A code from an app on the phone, for whoever wants one more step at sign-in. Supabase keeps the
// phones and checks the codes. Our API only lets someone in once their token says it was right.

/** What went wrong at Supabase, in our words. */
class StepError extends ApiError {
  constructor(message: string) {
    super(422, "second_step_failed", message);
  }
}

const WRONG = "That code didn't work. Take the one your app shows now, because it changes every 30 seconds.";

function problem(error: { name?: string; code?: string; status?: number }): StepError {
  if (error.name === "AuthSessionMissingError") return new StepError("Sign in with your email first.");
  if (error.code === "mfa_verification_failed" || error.code === "mfa_verification_rejected") return new StepError(WRONG);
  if (error.status === 429) return new StepError("That was a lot of tries. Wait a minute, then type a new code.");
  return new StepError("We can't reach the sign-in service right now. Try again in a minute.");
}

export type Phone = { id: string; addedAt: string };

/** The phones that someone has added. There's one, as long as nobody adds another by hand. */
export async function phones(): Promise<Phone[]> {
  const { data, error } = await getSupabase().auth.mfa.listFactors();
  if (error) throw problem(error);
  return data.totp.map(({ id, created_at }: { id: string; created_at: string }) => ({ id, addedAt: created_at }));
}

/** Raises this session to both steps. Throws a StepError with the words to show. */
export async function typeCode(code: string): Promise<void> {
  const known = await phones();
  let last: StepError = new StepError("There's no phone to check this with. Sign in again.");
  for (const { id } of known) {
    const { error } = await getSupabase().auth.mfa.challengeAndVerify({ factorId: id, code });
    if (!error) return;
    last = problem(error);
  }
  throw last;
}

export type NewPhone = { id: string; picture: string; secret: string; link: string };

/** A phone that counts once it has shown a code. */
export async function addPhone(): Promise<NewPhone> {
  const { mfa } = getSupabase().auth;
  const { data: before } = await mfa.listFactors();
  // Somebody who closed the window before typing a code left one behind, and there can only be ten.
  for (const { id, status } of before?.all ?? []) if (status === "unverified") await mfa.unenroll({ factorId: id });
  const { data, error } = await mfa.enroll({
    factorType: "totp",
    issuer: "Landswell",
    friendlyName: `Phone ${new Date().toISOString()}`,
  });
  if (error) throw problem(error);
  return { id: data.id, picture: data.totp.qr_code, secret: data.totp.secret, link: data.totp.uri };
}

export async function provePhone(id: string, code: string): Promise<void> {
  const { error } = await getSupabase().auth.mfa.challengeAndVerify({ factorId: id, code });
  if (error) throw problem(error);
}

/** For one that never showed a code. Nobody waits for it. */
export async function dropPhone(id: string): Promise<void> {
  await getSupabase().auth.mfa.unenroll({ factorId: id });
}

/** From here on the link from the email is enough again. */
export async function turnOff(): Promise<void> {
  const { auth } = getSupabase();
  for (const { id } of await phones()) {
    const { error } = await auth.mfa.unenroll({ factorId: id });
    if (error) throw problem(error);
  }
  await auth.refreshSession();
}

/** Shown once. The one before it stops working. */
export const newSpareCode = async () => (await call(getApi().POST("/me/second-step/spare"))).code;

export const spareCodeMadeAt = async () => (await call(getApi().GET("/me/second-step"))).spare_made_at;

/** In without the phone. Turns the second step off and signs out everywhere else. */
export async function enterWithSpareCode(code: string): Promise<void> {
  await call(getApi().POST("/me/second-step/lost", { body: { code } }));
}

export async function signOutElsewhere(): Promise<void> {
  const { error } = await getSupabase().auth.signOut({ scope: "others" });
  if (error) throw problem(error);
}

/** "JBSW Y3DP EHPK 3PXP", to type by hand. */
export const inGroups = (secret: string) => secret.match(/.{1,4}/g)?.join(" ") ?? secret;
