import { connection } from "next/server";

import { REPOSITORY, SITE } from "@/lib/site";

/** Where to report a hole in Landswell (RFC 9116). People who look for holes look here first. */
export async function GET() {
  await connection();
  // It has to say until when it holds, and a year is the most. This way it never runs out.
  const expires = new Date(Date.now() + 180 * 24 * 60 * 60 * 1000).toISOString().replace(/\.\d+Z$/, "Z");
  const lines = [
    "# Please write in private. SECURITY.md says what counts and what not to try.",
    `Contact: ${REPOSITORY}/security/advisories/new`,
    `Expires: ${expires}`,
    "Preferred-Languages: en",
    `Canonical: ${SITE}/.well-known/security.txt`,
    `Policy: ${REPOSITORY}/blob/main/SECURITY.md`,
  ];
  return new Response(`${lines.join("\n")}\n`, {
    headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "public, max-age=86400" },
  });
}
